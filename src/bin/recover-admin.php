<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap;
use VpsControl\Mfa;
use VpsControl\PanelDatabase;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
require_once __DIR__ . '/../app/AdministratorBootstrap.php';
require_once __DIR__ . '/../app/Mfa.php';
require_once __DIR__ . '/interactive-password.php';

if ($argc !== 3) {
    fwrite(STDERR, "Uso: php recover-admin.php /caminho/privado/panel.sqlite3 usuario\n");
    exit(2);
}
try {
    requirePanelTerminal();
    umask(0077);
    $username = AdministratorBootstrap::username($argv[2]);
    $database = PanelDatabase::open($argv[1]);
    $password = confirmedPassword('Nova senha do administrador:');
    Mfa::recoverAdministrator($database, $username, $password, time());
    unset($password);
    fwrite(STDOUT, "OK senha redefinida, sessões e códigos revogados. Cadastre o autenticador no próximo login.\n");
} catch (DomainException $error) {
    fwrite(STDERR, 'ERRO ' . $error->getMessage() . PHP_EOL);
    exit(1);
} catch (Throwable $error) {
    fwrite(STDERR, "ERRO recuperação não concluída. Confira o banco e as permissões locais.\n");
    exit(1);
}
