<?php
declare(strict_types=1);

use VpsControl\PanelDatabase;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
require_once __DIR__ . '/../app/PanelDatabase.php';
require_once __DIR__ . '/interactive-password.php';

if ($argc !== 3 || $argv[1] !== 'migrate') {
    fwrite(STDERR, "Uso: php sites-inventory.php migrate /caminho/privado/panel.sqlite3\n");
    exit(2);
}
try {
    requirePanelAccount();
    umask(0077);
    $database = PanelDatabase::open($argv[2]);
    PanelDatabase::migrateSites($database);
    fwrite(STDOUT, "OK migração do inventário aplicada ou já presente.\n");
} catch (Throwable) {
    fwrite(STDERR, "ERRO migração indisponível. Confira o backup, esquema e permissões.\n");
    exit(1);
}
