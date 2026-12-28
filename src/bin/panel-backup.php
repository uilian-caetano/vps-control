<?php
declare(strict_types=1);
if (PHP_SAPI!=='cli') exit(1);
require __DIR__.'/../app/PanelBackup.php';
if ($argc!==5) {
    fwrite(STDERR,"Uso: php8.4 panel-backup.php backup|restore origem destino-novo arquivo-chave\n");
    exit(2);
}
try {
    \VpsControl\PanelBackup::execute(...array_slice($argv,1));
    echo "OK cópia concluída em destino separado.\n";
} catch (Throwable $e) {
    fwrite(STDERR,"FALHA na cópia. Confira permissões, chave, esquema e integridade.\n");
    exit(1);
}
