<?php
declare(strict_types=1);

use VpsControl\PanelDatabase;
use VpsControl\SecurityAudit;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
require_once __DIR__ . '/../app/PanelDatabase.php';
require_once __DIR__ . '/../app/SecurityAudit.php';
require_once __DIR__ . '/interactive-password.php';

if ($argc !== 3 || !in_array($argv[1], ['migrate', 'prune'], true)) {
    fwrite(STDERR, "Uso: php auth-security.php migrate|prune /caminho/privado/panel.sqlite3\n");
    exit(2);
}
try {
    requirePanelAccount();
    umask(0077);
    $database = PanelDatabase::open($argv[2]);
    if ($argv[1] === 'migrate') {
        PanelDatabase::migrateAuthSecurity($database);
        fwrite(STDOUT, "OK migração de limites e auditoria aplicada ou já presente.\n");
    } else {
        if (PanelDatabase::version($database) !== 4) {
            throw new DomainException('Aplique a migração de segurança primeiro.');
        }
        $deleted = SecurityAudit::prune($database, time());
        fwrite(STDOUT, "OK retenção de 30 dias aplicada. Eventos expirados removidos: $deleted.\n");
    }
} catch (DomainException $error) {
    fwrite(STDERR, 'ERRO ' . $error->getMessage() . PHP_EOL);
    exit(1);
} catch (Throwable $error) {
    fwrite(STDERR, "ERRO manutenção de segurança indisponível. Confira o SQLite e as permissões.\n");
    exit(1);
}
