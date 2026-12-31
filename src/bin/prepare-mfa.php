<?php
declare(strict_types=1);

use VpsControl\Mfa;
use VpsControl\PanelDatabase;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
require_once __DIR__ . '/../app/PanelDatabase.php';
require_once __DIR__ . '/../app/Mfa.php';
require_once __DIR__ . '/interactive-password.php';

if ($argc !== 3) {
    fwrite(STDERR, "Uso: php prepare-mfa.php /caminho/privado/panel.sqlite3 /diretorio/da-chave/mfa.key\n");
    exit(2);
}
try {
    requirePanelAccount();
    umask(0077);
    $database = PanelDatabase::open($argv[1]);
    $version = PanelDatabase::version($database);
    if ($version < 2 || dirname($argv[1]) === dirname($argv[2])) {
        throw new DomainException('Aplique a migração de sessões e use um diretório separado para a chave.');
    }
    if ($version === 2) {
        Mfa::prepareKey($argv[2]);
    }
    Mfa::readKey($argv[2]);
    PanelDatabase::migrateMfa($database);
    fwrite(STDOUT, "OK migração de MFA e proteção da chave verificadas.\n");
} catch (DomainException $error) {
    fwrite(STDERR, 'ERRO ' . $error->getMessage() . PHP_EOL);
    exit(1);
} catch (Throwable $error) {
    fwrite(STDERR, "ERRO preparação de MFA indisponível. Confira PHP Sodium, SQLite, permissões e backup.\n");
    exit(1);
}
