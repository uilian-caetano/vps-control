<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap;

if (PHP_SAPI !== 'cli') {
    exit(1);
}

ini_set('display_errors', 'stderr');
require_once __DIR__ . '/../app/AdministratorBootstrap.php';
require_once __DIR__ . '/interactive-password.php';

try {
    $database = $argv[1] ?? '';
    $username = $argv[2] ?? '';
    if ($argc !== 3 || $database === '' || $username === '') {
        fwrite(STDERR, "Uso: php create-first-admin.php /caminho/privado/panel.sqlite3 usuario\n");
        exit(2);
    }
    requirePanelTerminal();

    umask(0077);
    AdministratorBootstrap::username($username);
    AdministratorBootstrap::checkAvailable($database);
    $hash = AdministratorBootstrap::passwordHash(confirmedPassword('Senha do primeiro administrador:'));
    AdministratorBootstrap::create($database, $username, $hash);
    unset($hash);
    fwrite(STDOUT, "OK primeiro administrador criado.\n");
} catch (DomainException $error) {
    fwrite(STDERR, 'ERRO ' . $error->getMessage() . PHP_EOL);
    exit(1);
} catch (Throwable $error) {
    fwrite(STDERR, "ERRO não foi possível concluir o bootstrap. Confira o SQLite, Argon2id e as permissões locais.\n");
    exit(1);
}
