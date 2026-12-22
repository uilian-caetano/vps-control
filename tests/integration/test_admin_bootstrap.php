<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap as Admin;

require_once __DIR__ . '/../../src/app/AdministratorBootstrap.php';

const SYNTHETIC = 'synthetic test phrase for bootstrap';

function check(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

function expectDomain(callable $action): void
{
    try {
        $action();
    } catch (DomainException) {
        return;
    }
    throw new RuntimeException('Expected a rejected operation.');
}

if (($argv[1] ?? '') === '--worker') {
    try {
        Admin::create($argv[2], $argv[3], Admin::passwordHash(SYNTHETIC));
        exit(0);
    } catch (DomainException) {
        exit(3);
    }
}

umask(0077);
$directory = realpath(sys_get_temp_dir()) . DIRECTORY_SEPARATOR . 'vps-admin-' . bin2hex(random_bytes(8));
check(mkdir($directory, 0700), 'Cannot create test directory.');

try {
    $directory = realpath($directory);
    $db = $directory . DIRECTORY_SEPARATOR . 'panel.sqlite3';
    $other = $directory . DIRECTORY_SEPARATOR . 'foreign.sqlite3';
    $restored = $directory . DIRECTORY_SEPARATOR . 'restored.sqlite3';
    $parallel = $directory . DIRECTORY_SEPARATOR . 'parallel.sqlite3';
    $hash = Admin::passwordHash(SYNTHETIC);
    check(password_get_info($hash)['algoName'] === 'argon2id', 'Incorrect password hash algorithm.');
    expectDomain(static fn () => Admin::passwordHash('too short'));
    expectDomain(static fn () => Admin::passwordHash("valid length but\ncontains a line break"));
    expectDomain(static fn () => Admin::username('bad/name'));

    Admin::checkAvailable($db);
    check(!file_exists($db), 'Availability check created a database.');
    Admin::create($db, 'Admin.Principal', $hash);
    $conn = new PDO('sqlite:' . $db, null, null, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
    $row = $conn->query('SELECT username, password_hash FROM administrators')->fetch(PDO::FETCH_ASSOC);
    check($row['username'] === 'admin.principal', 'Username normalization failed.');
    check($row['password_hash'] !== SYNTHETIC && password_verify(SYNTHETIC, $row['password_hash']),
        'Stored hash verification failed.');
    expectDomain(static fn () => Admin::checkAvailable($db));
    expectDomain(static fn () => Admin::create($db, 'second-admin', $hash));

    $conn->exec('VACUUM INTO ' . $conn->quote($restored));
    if (PHP_OS_FAMILY !== 'Windows') {
        chmod($restored, 0600);
    }
    $backup = new PDO('sqlite:' . $restored);
    check($backup->query('PRAGMA integrity_check')->fetchColumn() === 'ok', 'Backup integrity failed.');
    check((int) $backup->query('SELECT COUNT(*) FROM administrators')->fetchColumn() === 1,
        'Restored database lost the administrator.');
    expectDomain(static fn () => Admin::checkAvailable($restored));
    $backup = null;

    $conn->exec('DELETE FROM administrators');
    expectDomain(static fn () => Admin::create($db, 'replacement', $hash));
    $conn = null;

    $foreign = new PDO('sqlite:' . $other);
    $foreign->exec('CREATE TABLE existing_data (value TEXT)');
    $foreign->exec("INSERT INTO existing_data VALUES ('preserve this')");
    $foreign = null;
    if (PHP_OS_FAMILY !== 'Windows') {
        chmod($other, 0600);
        $alias = $directory . DIRECTORY_SEPARATOR . 'alias.sqlite3';
        check(symlink($other, $alias), 'Cannot create fixture symlink.');
        expectDomain(static fn () => Admin::checkAvailable($alias));
    }
    $before = hash_file('sha256', $other);
    expectDomain(static fn () => Admin::create($other, 'refused', $hash));
    check(hash_file('sha256', $other) === $before, 'An existing database was modified.');

    $processes = [];
    foreach (['parallel-one', 'parallel-two'] as $name) {
        $process = proc_open(
            [PHP_BINARY, __FILE__, '--worker', $parallel, $name],
            [0 => STDIN, 1 => STDOUT, 2 => STDERR],
            $pipes,
        );
        check(is_resource($process), 'Cannot start concurrent bootstrap.');
        $processes[] = $process;
    }
    $statuses = array_map('proc_close', $processes);
    sort($statuses);
    check($statuses === [0, 3], 'Concurrent bootstrap did not create exactly one administrator.');
    $verification = new PDO('sqlite:' . $parallel);
    check((int) $verification->query('SELECT COUNT(*) FROM administrators')->fetchColumn() === 1,
        'Concurrent database contains an unexpected number of administrators.');
    $verification = null;
    echo "OK bootstrap, single use, concorrência, restauração e preservação.\n";
} finally {
    foreach (glob($directory . DIRECTORY_SEPARATOR . '*') as $path) {
        unlink($path);
    }
    rmdir($directory);
}
