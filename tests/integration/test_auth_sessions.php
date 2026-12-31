<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap as Admin;
use VpsControl\Authentication;
use VpsControl\PanelDatabase;

require_once __DIR__ . '/../../src/app/AdministratorBootstrap.php';
require_once __DIR__ . '/../../src/app/Authentication.php';

function check(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

umask(0077);
$directory = realpath(sys_get_temp_dir()) . DIRECTORY_SEPARATOR . 'vps-auth-' . bin2hex(random_bytes(8));
check(mkdir($directory, 0700), 'Unable to create a test directory.');
try {
    $path = realpath($directory) . DIRECTORY_SEPARATOR . 'panel.sqlite3';
    $password = 'synthetic password for automated verification';
    $oldHash = password_hash($password, PASSWORD_ARGON2ID,
        ['memory_cost' => 8192, 'time_cost' => 2, 'threads' => 1]);
    Admin::create($path, 'automation-admin', $oldHash);
    if (PHP_OS_FAMILY !== 'Windows') {
        // A present auxiliary file is still checked without following links.
        $aux=$path.'-journal';
        check(symlink($path,$aux),'Unable to create auxiliary symlink fixture.');
        expectUnsafeAux($path);unlink($aux);
        check(file_put_contents($aux,'synthetic')!==false,'Unable to create auxiliary file.');
        chmod($aux,0644);expectUnsafeAux($path);unlink($aux);
        check(mkdir($aux,0700),'Unable to create auxiliary directory.');
        expectUnsafeAux($path);rmdir($aux);
        check(link($path,$aux),'Unable to create auxiliary hardlink.');
        expectUnsafeAux($path);unlink($aux);
    }
    $connection = PanelDatabase::open($path);
    check(PanelDatabase::version($connection) === 1, 'Expected version 1.');
    PanelDatabase::migrateSessions($connection);
    PanelDatabase::migrateSessions($connection);
    check(PanelDatabase::version($connection) === 2, 'Expected version 2.');
    check($connection->query('SELECT password_hash FROM administrators')->fetchColumn() === $oldHash,
        'Migration changed a stored password hash.');

    $auth = new Authentication($connection);
    $now = 10000;
    $visitor = $auth->startAnonymous($now);
    $anon = $auth->session($visitor['token'], $now);
    check($anon !== null && $anon['administrator_id'] === null, 'Expected a pre-authentication session.');
    check($auth->session($visitor['token'], $now + 600) === null, 'Anonymous session failed to expire.');
    check($auth->session('bad-token', $now) === null, 'Invalid cookie accepted.');
    check($auth->signIn($anon, 'automation-admin', 'incorrect', $now) === null, 'Wrong password accepted.');
    check($auth->signIn($anon, 'nonexistent-user', $password, $now) === null, 'Unknown user accepted.');

    $first = $auth->signIn($anon, 'automation-admin', $password, $now);
    check($first !== null && $first['token'] !== $visitor['token'], 'Authentication did not rotate the token.');
    check($auth->session($visitor['token'], $now) === null, 'Previous token remained active.');
    check($auth->signIn($anon, 'automation-admin', $password, $now) === null, 'Pre-authentication reused.');
    $newHash = $connection->query('SELECT password_hash FROM administrators')->fetchColumn();
    check($newHash !== $oldHash && password_verify($password, $newHash), 'Rehash failed.');
    check((int) $connection->query("SELECT COUNT(*) FROM administrator_sessions WHERE token_hash = "
        . $connection->quote($first['token']))->fetchColumn() === 0, 'Raw session token stored.');
    $session = $auth->session($first['token'], $now);
    check($session['username'] === 'automation-admin' && $session['csrf_token'] !== $visitor['csrf_token'],
        'Authentication did not rotate the CSRF token.');

    $second = $auth->startAnonymous($now);
    $second = $auth->signIn($auth->session($second['token'], $now), 'automation-admin', $password, $now);
    check($auth->touch($session, $now + 600), 'Active session refresh failed.');
    check($auth->session($first['token'], $now + 1200) !== null, 'Idle timeout did not refresh.');
    check($auth->session($second['token'], $now + 1200) === null, 'Idle session did not expire.');
    $auth->revokeOtherSessions($session, $now + 600);
    check($auth->session($second['token'], $now) === null, 'Other sessions remained active.');
    check($auth->session($first['token'], $now + 1200) !== null, 'Current session was revoked.');
    for ($step = 1200; $step < Authentication::ABSOLUTE_SECONDS; $step += 600) {
        check($auth->touch($session, $now + $step), 'Session unexpectedly expired before absolute limit.');
    }
    check($auth->session($first['token'], $now + Authentication::ABSOLUTE_SECONDS) === null,
        'Absolute timeout failed.');
    check(!$auth->touch($session, $now + Authentication::ABSOLUTE_SECONDS), 'Expired session revived.');
    $auth->revoke($session);
    check($auth->session($first['token'], $now) === null, 'Revoked session remained active.');
    expectClosed($path);

    $auth = $connection = null;
    echo "OK migração, rehash, rotação, expiração e revogação de sessões.\n";
} finally {
    foreach (glob($directory . DIRECTORY_SEPARATOR . '*') as $file) {
        unlink($file);
    }
    rmdir($directory);
}

function expectClosed(string $path): void
{
    try {
        Admin::checkAvailable($path);
    } catch (DomainException) {
        return;
    }
    throw new RuntimeException('Bootstrap reopened after migration.');
}

function expectUnsafeAux(string $path): void
{
    try {
        PanelDatabase::open($path);
    } catch (DomainException) {
        return;
    }
    throw new RuntimeException('Unsafe SQLite auxiliary file accepted.');
}
