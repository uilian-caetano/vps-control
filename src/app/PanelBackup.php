<?php
declare(strict_types=1);

namespace VpsControl;

use RuntimeException;
use PDO;

require_once __DIR__.'/PanelDatabase.php';

final class PanelBackup
{
    private const CHUNK = 65536;
    private const LIMIT = 268435456;

    private static function check(bool $ok): void
    {
        if (!$ok) throw new RuntimeException('Backup recusado por integridade, espaço ou permissões.');
    }

    private static function privateFile(string $path): void
    {
        clearstatcache(true, $path);
        $s = lstat($path);
        self::check($s !== false && is_file($path) && !is_link($path) && $s['nlink'] === 1
            && $s['uid'] === posix_geteuid() && in_array($s['mode'] & 0777,[0400,0600],true));
    }

    private static function keyFile(string $path): void
    {
        // systemd LoadCredential can retain root ownership and grant read access
        // to the service UID via an ACL (stat then reports mode 0440).
        // Limit this exception to the dedicated service credential directory.
        $directory = '/run/credentials/vps-control-backups.service';
        if ($path !== $directory.'/backup.key' || getenv('CREDENTIALS_DIRECTORY') !== $directory) {
            self::privateFile($path);
            return;
        }
        clearstatcache(true);
        $parent = lstat($directory);
        $s = lstat($path);
        $uid = posix_geteuid();
        self::check($parent !== false && $s !== false && realpath($directory) === $directory
            && realpath($path) === $path && is_dir($directory) && !is_link($directory)
            && is_file($path) && !is_link($path) && $s['nlink'] === 1
            && ($parent['uid'] === 0 || $parent['uid'] === $uid)
            && in_array($parent['mode'] & 07777, [0500,0550], true)
            && (($s['uid'] === 0 && in_array($s['mode'] & 07777, [0400,0440], true))
                || ($s['uid'] === $uid && ($s['mode'] & 07777) === 0400))
            && is_readable($path));
    }

    private static function validate(PDO $db): void
    {
        $db->exec('PRAGMA trusted_schema=OFF');
        self::check(in_array(PanelDatabase::version($db),[5,6],true)
            && $db->query('PRAGMA integrity_check')->fetchColumn() === 'ok'
            && $db->query('PRAGMA foreign_key_check')->fetch() === false);
    }

    private static function write($out, string $bytes): void
    {
        self::check(fwrite($out, $bytes) === strlen($bytes));
    }

    private static function encrypt($in, $out, string $key): void
    {
        [$state,$header] = sodium_crypto_secretstream_xchacha20poly1305_init_push($key);
        self::write($out, $header);
        do {
            $data = fread($in, self::CHUNK);
            self::check($data !== false);
            $last = feof($in);
            $tag = $last ? SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL :
                SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_MESSAGE;
            $frame = sodium_crypto_secretstream_xchacha20poly1305_push($state, $data, '', $tag);
            self::write($out, pack('N', strlen($frame)).$frame);
        } while (!$last);
    }

    private static function decrypt($in, $out, string $key): void
    {
        $header = fread($in, SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_HEADERBYTES);
        $state = sodium_crypto_secretstream_xchacha20poly1305_init_pull($header, $key);
        do {
            $prefix = fread($in, 4);
            self::check(strlen($prefix) === 4);
            $length = unpack('N', $prefix)[1];
            self::check($length >= 17 && $length <= self::CHUNK + 17);
            $frame = fread($in, $length);
            self::check(strlen($frame) === $length);
            $pair = sodium_crypto_secretstream_xchacha20poly1305_pull($state, $frame);
            self::check($pair !== false);
            [$data,$tag] = $pair;
            self::write($out, $data);
            self::check(ftell($out) <= self::LIMIT);
        } while ($tag !== SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL);
        self::check(fread($in,1) === '' && feof($in));
    }

    public static function daily(string $source, string $directory, string $key): void
    {
        PanelDatabase::path($directory.'/check.sqlite3');
        $archive=$directory.'/panel-'.gmdate('Ymd-His').'-'.bin2hex(random_bytes(6)).'.enc';
        self::execute('backup',$source,$archive,$key);
        $restored=$directory.'/verify-'.bin2hex(random_bytes(8)).'.sqlite3';
        try {
            self::execute('restore',$archive,$restored,$key);
        } finally {
            if (is_file($restored)) unlink($restored);
        }
        $entries=[];
        foreach (new \DirectoryIterator($directory) as $entry) {
            if (!$entry->isLink() && $entry->isFile()
                && preg_match('/^panel-[0-9]{8}-[0-9]{6}-[a-f0-9]{12}\.enc$/D',$entry->getFilename())) {
                $entries[]=$entry->getPathname();
            }
        }
        rsort($entries,SORT_STRING);
        $entries=array_values(array_diff($entries,[$archive]));
        foreach (array_slice($entries,6) as $expired) {
            self::privateFile($expired);
            self::check(unlink($expired));
        }
    }

    public static function execute(string $action, string $source, string $target, string $keyPath): void
    {
        self::check(in_array($action,['backup','restore'],true) && PHP_SAPI === 'cli'
            && function_exists('posix_geteuid') && extension_loaded('sodium'));
        if ($action === 'restore') PanelDatabase::path($target);
        $dir = dirname($target);
        PanelDatabase::path($dir.'/snapshot.sqlite3');
        self::check(realpath($dir) === $dir && fileowner($dir) === posix_geteuid()
            && (fileperms($dir) & 0777) === 0700 && !file_exists($target) && !is_link($target));
        self::privateFile($source);
        self::keyFile($keyPath);
        self::check(filesize($keyPath) === 32 && filesize($source) <= self::LIMIT + 100000
            && disk_free_space($dir) > self::LIMIT * 2 + 1048576);
        $lock = fopen($dir, 'r');
        self::check($lock !== false && flock($lock, LOCK_EX | LOCK_NB));
        $old = umask(0077);
        $tmp = $dir.'/snapshot-'.bin2hex(random_bytes(16)).'.sqlite3';
        $output = $dir.'/copy-'.bin2hex(random_bytes(16)).'.sqlite3';
        try {
            $key = file_get_contents($keyPath);
            if ($action === 'backup') {
                $db = PanelDatabase::open($source, true);
                self::validate($db);
                self::check((int)$db->query('PRAGMA page_count')->fetchColumn()
                    * (int)$db->query('PRAGMA page_size')->fetchColumn() <= self::LIMIT);
                $db->exec('VACUUM INTO '.$db->quote($tmp));
                $db = null;
                self::validate(PanelDatabase::open($tmp, true));
            }
            $in = fopen($action === 'backup' ? $tmp : $source, 'rb');
            $out = fopen($output, 'xb');
            if ($action === 'backup') self::encrypt($in, $out, $key);
            else self::decrypt($in, $out, $key);
            self::check(fsync($out));
            fclose($out);
            fclose($in);
            if ($action === 'restore') {
                $db = PanelDatabase::open($output);
                self::validate($db);
                $db->exec('DELETE FROM administrator_sessions');
                self::validate($db);
                $db = null;
            }
            self::check(link($output, $target));
        } finally {
            if (isset($key) && is_string($key)) sodium_memzero($key);
            foreach ([$tmp, $output] as $file) {
                foreach (['','-journal','-wal','-shm'] as $suffix) {
                    if (is_file($file.$suffix)) unlink($file.$suffix);
                }
            }
            umask($old);
            fclose($lock);
        }
    }
}
