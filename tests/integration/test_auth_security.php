<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap as Admin;
use VpsControl\AttemptLimiter;
use VpsControl\PanelDatabase;
use VpsControl\SecurityAudit;

require_once __DIR__ . '/../../src/app/AdministratorBootstrap.php';
require_once __DIR__ . '/../../src/app/AttemptLimiter.php';
require_once __DIR__ . '/../../src/app/SecurityAudit.php';

function check(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

umask(0077);
$directory = realpath(sys_get_temp_dir()) . DIRECTORY_SEPARATOR . 'vps-auth-controls-' . bin2hex(random_bytes(8));
check(mkdir($directory, 0700), 'Diretório temporário indisponível.');
try {
    $path = $directory . DIRECTORY_SEPARATOR . 'panel.sqlite3';
    $password = Admin::passwordHash('synthetic password for security tests');
    Admin::create($path, 'validacao-admin', $password);
    $database = PanelDatabase::open($path);
    PanelDatabase::migrateSessions($database);
    PanelDatabase::migrateMfa($database);
    $now = 60 * 86400;
    $database->exec("INSERT INTO administrator_mfa_events VALUES (42, 1, 'totp_enrolled', $now)");
    $database->exec("INSERT INTO administrator_sessions VALUES ('old-token', 1, 'csrf', 12000, 15000, 0)");
    PanelDatabase::migrateAuthSecurity($database);
    PanelDatabase::migrateAuthSecurity($database);
    check(PanelDatabase::version($database) === 4 &&
        $database->query('SELECT password_hash FROM administrators')->fetchColumn() === $password &&
        $database->query('SELECT token_hash FROM administrator_sessions')->fetchColumn() === 'old-token' &&
        $database->query('SELECT event FROM security_audit_events WHERE id = 42')->fetchColumn() === 'totp_enrolled',
        'Migração perdeu dados ou exigiu redefinir o administrador.');

    $limits = new AttemptLimiter($database, random_bytes(32));
    $first = $limits->origin('192.0.2.1');
    $second = $limits->origin('192.0.2.2');
    check($first !== $second && $first === $limits->origin('::ffff:192.0.2.1') &&
        $limits->origin('2001:db8:1:2::11') === $limits->origin('2001:0db8:0001:0002::ff') &&
        $limits->origin('2001:db8:1:2::11') !== $limits->origin('2001:db8:1:3::11'), 'Normalização de origens divergente.');
    try {
        $limits->origin('192.0.2.1,192.0.2.2');
        throw new RuntimeException('Origem inválida aceita.');
    } catch (DomainException) {
        // Only the peer address is accepted.
    }

    for ($attempt = 0; $attempt < 10; $attempt++) {
        $name = $attempt % 2 === 0 ? 'Validacao-Admin' : 'validacao-admin';
        check($limits->password($name, $attempt < 5 ? $first : $second, $now) === 0, 'Conta bloqueada antes do limite.');
    }
    check($limits->password('VALIDACAO-ADMIN', $second, $now + 1) === 299, 'Limite não agregou conta e origens.');
    check($limits->password('outra-conta', $second, $now + 1) === 0, 'Conta diferente bloqueada indevidamente.');
    check($limits->password('VALIDACAO-ADMIN', $second, $now + 300) === 0, 'Janela da conta não expirou.');

    $now += 600;
    for ($attempt = 0; $attempt < 10; $attempt++) {
        check($limits->factor('validacao-admin', $attempt < 5 ? $first : $second, $now, 1) === 0,
            'Segundo fator bloqueado antes do limite.');
    }
    check($limits->factor('validacao-admin', $second, $now, 1) === 300, 'Segundo fator não teve limite por conta.');
    check($limits->password('validacao-admin', $second, $now) === 0, 'Limite de MFA alterou a quota de senha da conta.');
    for ($attempt = 0; $attempt < 18; $attempt++) {
        check($limits->password('teste-origem-' . $attempt, $second, $now) === 0, 'Origem bloqueada antes do limite.');
    }
    check($limits->password('nova-conta', $second, $now) === 300 &&
        $limits->password('nova-conta', $first, $now) === 0, 'Origem não agregou etapas ou atingiu outro IP.');

    $now += 600;
    for ($attempt = 0; $attempt < 80; $attempt++) {
        $origin = $limits->origin('198.51.100.' . (1 + $attempt % 8));
        check($limits->password('teste-global-' . $attempt, $origin, $now) === 0, 'Painel bloqueado antes do limite global.');
    }
    check($limits->factor('validacao-admin', $first, $now, 1) === 300 &&
        $limits->password('nova-conta', $second, $now + 299) === 1 &&
        $limits->password('nova-conta', $second, $now + 300) === 0, 'Limite global ou expiração divergente.');
    for ($attempt = 0; $attempt < 40; $attempt++) {
        check($limits->form($first, $now + 300) === 0, 'Limite do formulário antecipado.');
    }
    check($limits->form($first, $now + 301) === 299 && $limits->form($second, $now + 301) === 0,
        'Limite de emissão de pré-sessão divergente.');

    $cutoff = $now - SecurityAudit::RETENTION_SECONDS;
    PanelDatabase::write($database, static function () use ($database, $cutoff): void {
        for ($index = 0; $index < 1002; $index++) {
            SecurityAudit::record($database, 'logout', $cutoff - 1, 1);
        }
        SecurityAudit::record($database, 'logout', $cutoff, 1);
    });
    check(SecurityAudit::prune($database, $now) === 1002 && SecurityAudit::prune($database, $now) === 0 &&
        (int) $database->query('SELECT MIN(occurred_at) FROM security_audit_events')->fetchColumn() === $cutoff &&
        (int) $database->query("SELECT COUNT(*) FROM security_audit_events WHERE event = 'limit_reached'")->fetchColumn() === 5,
        'Retenção em lotes ou registro de limites divergente.');
    $database = $limits = null;
    echo "OK migração, limites por conta/origem/global, expiração e retenção da auditoria.\n";
} finally {
    foreach (glob($directory . DIRECTORY_SEPARATOR . '*') as $file) {
        unlink($file);
    }
    rmdir($directory);
}
