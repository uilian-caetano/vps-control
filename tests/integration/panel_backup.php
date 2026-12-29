<?php
declare(strict_types=1);
use VpsControl\PanelBackup;
use VpsControl\PanelDatabase;
require __DIR__.'/../../src/app/PanelBackup.php';
umask(0077);
$dir='/tmp/vps-backup-'.bin2hex(random_bytes(12));
mkdir($dir,0700);
try {
    $path="$dir/panel.sqlite3";
    $db=new PDO("sqlite:$path");
    $db->exec('PRAGMA application_id='.PanelDatabase::APPLICATION_ID);
    $db->exec('PRAGMA user_version=5');
    $db->exec("CREATE TABLE administrator_sessions(id INTEGER); INSERT INTO administrator_sessions VALUES (1)");
    $db->exec("CREATE TABLE content(payload BLOB); INSERT INTO content VALUES (randomblob(150000))");
    $payload=$db->query("SELECT payload FROM content")->fetchColumn();
    $key="$dir/key";
    file_put_contents($key,random_bytes(32));
    $archive="$dir/panel.enc";
    $target="$dir/recovered.sqlite3";
    PanelBackup::execute('backup',$path,$archive,$key);
    PanelBackup::execute('restore',$archive,$target,$key);
    $copy=PanelDatabase::open($target,true);
    if ($copy->query('SELECT payload FROM content')->fetchColumn()!==$payload ||
        $copy->query('SELECT COUNT(*) FROM administrator_sessions')->fetchColumn()!=0 ||
        $db->query('SELECT COUNT(*) FROM administrator_sessions')->fetchColumn()!=1) {
        throw new RuntimeException('Restauração divergente');
    }
    try {
        PanelBackup::execute('restore',$archive,$path,$key);
        throw new LogicException('Destino ocupado foi aceito');
    } catch (RuntimeException $error) {}
    // A caller cannot opt an ordinary group-readable key into the systemd exception.
    chmod($key,0440);
    $previousCredential = getenv('CREDENTIALS_DIRECTORY');
    putenv('CREDENTIALS_DIRECTORY='.$dir);
    $refused = false;
    try {
        PanelBackup::execute('backup',$path,"$dir/unsafe.enc",$key);
    } catch (RuntimeException $error) {
        $refused = true;
    } finally {
        putenv($previousCredential === false ? 'CREDENTIALS_DIRECTORY' : 'CREDENTIALS_DIRECTORY='.$previousCredential);
    }
    if (!$refused || file_exists("$dir/unsafe.enc")) throw new LogicException('Chave comum insegura aceita');
    chmod($key,0400);
    if (($argv[1]??'') === '--systemd-credential') {
        $credential='/run/credentials/vps-control-backups.service/backup.key';
        if (getenv('CREDENTIALS_DIRECTORY')!==dirname($credential) || posix_geteuid()===0
            || fileowner($credential)!==0 || (fileperms($credential)&0777)!==0440) {
            throw new LogicException('Fixture ACL de credencial divergente');
        }
        PanelBackup::execute('backup',$path,"$dir/systemd.enc",$credential);
        PanelBackup::execute('restore',"$dir/systemd.enc","$dir/systemd.sqlite3",$credential);
        $copy=PanelDatabase::open("$dir/systemd.sqlite3",true);
        if ($copy->query('SELECT payload FROM content')->fetchColumn()!==$payload) {
            throw new LogicException('Restauração com credencial systemd divergente');
        }
        echo "OK credencial root com ACL e restauração sob UID de serviço\n";
    }
    for ($i=0;$i<8;++$i) {
        file_put_contents(sprintf('%s/panel-20200101-00000%d-abcdef012345.enc',$dir,$i),'old');
    }
    PanelBackup::daily($path,$dir,$key);
    if (count(glob($dir.'/panel-*.enc'))!==7 || !is_file($archive) || glob($dir.'/verify-*')) {
        throw new RuntimeException('Falha na retenção');
    }
    $original=file_get_contents($archive);
    foreach ([$original.'x',substr($original,0,-1),$original ^ str_repeat("\x01",strlen($original))] as $bad) {
        file_put_contents($archive,$bad);
        try {
            PanelBackup::execute('restore',$archive,"$dir/rejected.sqlite3",$key);
            throw new LogicException('Arquivo adulterado foi aceito');
        } catch (RuntimeException|SodiumException $error) {}
        if (file_exists("$dir/rejected.sqlite3")) throw new LogicException('Destino inválido publicado');
    }
    $db->exec("CREATE TABLE runtime_fixture(runtime TEXT NOT NULL); INSERT INTO runtime_fixture VALUES ('python-wsgi'); PRAGMA user_version=6");
    PanelBackup::execute('backup',$path,"$dir/runtime.enc",$key);
    PanelBackup::execute('restore',"$dir/runtime.enc","$dir/runtime.sqlite3",$key);
    $runtimeCopy=PanelDatabase::open("$dir/runtime.sqlite3",true);
    if (PanelDatabase::version($runtimeCopy)!==6||$runtimeCopy->query('SELECT runtime FROM runtime_fixture')->fetchColumn()!=='python-wsgi'
        ||$runtimeCopy->query('SELECT COUNT(*) FROM administrator_sessions')->fetchColumn()!=0) {
        throw new RuntimeException('Backup de inventário Python divergente.');
    }
    echo "OK backup, sessões, integridade e recusa de adulteração\n";
} finally {
    foreach (glob($dir.'/*') as $file) unlink($file);
    rmdir($dir);
}
