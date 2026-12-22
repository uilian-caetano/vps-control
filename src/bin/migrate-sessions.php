<?php
declare(strict_types=1);

use VpsControl\PanelDatabase;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
require_once __DIR__ . '/../app/PanelDatabase.php';

if ($argc !== 2 || !function_exists('posix_geteuid')) {
    fwrite(STDERR, "Uso: php migrate-sessions.php /caminho/privado/panel.sqlite3\n");
    exit(2);
}
$account = posix_getpwnam('vps-control-panel');
if ($account === false || $account['uid'] === 0 || $account['uid'] !== posix_geteuid()) {
    fwrite(STDERR, "ERRO execute a migração como vps-control-panel.\n");
    exit(1);
}

try {
    umask(0077);
    PanelDatabase::migrateSessions(PanelDatabase::open($argv[1]));
    fwrite(STDOUT, "OK migração de sessões aplicada ou já presente.\n");
} catch (Throwable $error) {
    fwrite(STDERR, "ERRO migração de sessões não aplicada. Confira o banco e o backup antes de repetir.\n");
    exit(1);
}
