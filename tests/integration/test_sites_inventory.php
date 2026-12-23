<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap as Admin;
use VpsControl\PanelDatabase;
use VpsControl\SiteInventory;

require_once __DIR__ . '/../../src/app/AdministratorBootstrap.php';
require_once __DIR__ . '/../../src/app/SiteInventory.php';

function ensure(bool $ok, string $message): void
{
    if (!$ok) {
        throw new RuntimeException($message);
    }
}

umask(0077);
$directory = realpath(sys_get_temp_dir()) . DIRECTORY_SEPARATOR . 'vps-sites-' . bin2hex(random_bytes(8));
ensure(mkdir($directory, 0700), 'Diretório temporário indisponível.');
try {
    $path = $directory . DIRECTORY_SEPARATOR . 'panel.sqlite3';
    Admin::create($path, 'admin-test', Admin::passwordHash('synthetic password for site inventory'));
    $db = PanelDatabase::open($path);
    PanelDatabase::migrateSessions($db);
    PanelDatabase::migrateMfa($db);
    PanelDatabase::migrateAuthSecurity($db);
    ensure(PanelDatabase::version($db) === 4, 'Esquema anterior inesperado.');
    PanelDatabase::migrateSites($db);
    PanelDatabase::migrateSites($db);
    ensure(PanelDatabase::version($db) === 5, 'Migração não idempotente.');
    $first = SiteInventory::register($db, 'fase4a', 'fase4a.test', true, 1, time());
    $second = SiteInventory::register($db, 'fase4b', 'fase4b.test', true, 1, time());
    ensure($first !== $second && count(SiteInventory::list($db)) === 2, 'Inventário perdeu site.');
    SiteInventory::addDomain($db, $first, 'www.fase4a.test', time());
    foreach ([
        ['fase4a', 'outro.test'], ['outro', 'fase4a.test'], ['../fora', 'fora.test'],
        ['terceiro', 'fora.local'], ['terceiro', '127.0.0.1'],
    ] as [$slug, $domain]) {
        try {
            SiteInventory::register($db, $slug, $domain, true, 1, time());
            throw new RuntimeException('Entrada inválida ou duplicada aceita.');
        } catch (DomainException|PDOException) {
            // Validation and uniqueness are both enforced.
        }
    }
    ensure(count(SiteInventory::list($db)) === 2 &&
        (int) $db->query('SELECT COUNT(*) FROM site_domains')->fetchColumn() === 3 &&
        $db->query('PRAGMA integrity_check')->fetchColumn() === 'ok', 'Transação parcial ou SQLite inválido.');
    echo "OK inventário, unicidade, transação, migração e autenticação preservados.\n";
} finally {
    unset($db);
    foreach (glob($directory . DIRECTORY_SEPARATOR . '*') ?: [] as $file) {
        unlink($file);
    }
    rmdir($directory);
}
