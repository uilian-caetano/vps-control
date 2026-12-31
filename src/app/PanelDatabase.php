<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use PDO;
use RuntimeException;
use Throwable;

final class PanelDatabase
{
    public const APPLICATION_ID = 0x56505343;

    public static function version(PDO $connection): int
    {
        $applicationId = (int) $connection->query('PRAGMA application_id')->fetchColumn();
        $version = (int) $connection->query('PRAGMA user_version')->fetchColumn();
        if ($applicationId === self::APPLICATION_ID && in_array($version, [1, 2, 3, 4, 5, 6], true)) {
            return $version;
        }
        if ($applicationId === 0 && $version === 0 &&
            (int) $connection->query('SELECT COUNT(*) FROM sqlite_master')->fetchColumn() === 0) {
            return 0;
        }

        throw new DomainException('Banco existente com esquema desconhecido ou incompatível.');
    }
    public static function migrateSessions(PDO $database): void
    {
        self::migrate($database, 1, 2, '002_admin_sessions.sql');
    }

    public static function migrateMfa(PDO $database): void
    {
        self::migrate($database, 2, 3, '003_administrator_mfa.sql');
    }

    public static function migrateAuthSecurity(PDO $database): void
    {
        self::migrate($database, 3, 4, '004_auth_security.sql');
    }

    public static function migrateSites(PDO $database): void
    {
        self::migrate($database, 4, 5, '005_sites_inventory.sql');
    }

    private static function migrate(PDO $database, int $from, int $to, string $filename): void
    {
        self::write($database, static function () use ($database, $from, $to, $filename): void {
            $version = self::version($database);
            if ($version < $from) {
                throw new DomainException('Aplique as migrações anteriores primeiro.');
            }
            if ($version === $from) {
                $sql = file_get_contents(__DIR__ . '/../../database/migrations/' . $filename);
                if ($sql === false) {
                    throw new RuntimeException('Arquivo de migração indisponível.');
                }
                $database->exec($sql);
                $database->exec('PRAGMA user_version = ' . $to);
            }
        });
    }

    public static function write(PDO $database, callable $operation): mixed
    {
        $database->exec('BEGIN IMMEDIATE');
        try {
            $result = $operation();
            $database->exec('COMMIT');
            return $result;
        } catch (Throwable $error) {
            $database->exec('ROLLBACK');
            throw $error;
        }
    }

    public static function exists(string $path): bool
    {
        clearstatcache(true, $path);
        return file_exists($path) || is_link($path);
    }

    public static function path(string $path): string
    {
        $parent = dirname($path);
        $directory = realpath($parent);
        if ($directory === false || $directory !== $parent || !is_dir($directory) ||
            !preg_match('/\A[a-zA-Z0-9_-]+\.sqlite3\z/', basename($path))) {
            throw new DomainException('Informe um caminho absoluto e canônico para um arquivo .sqlite3.');
        }
        $public = realpath(__DIR__ . '/../public');
        if ($public !== false && ($directory === $public ||
            str_starts_with($directory, $public . DIRECTORY_SEPARATOR))) {
            throw new DomainException('O SQLite precisa ficar fora da raiz web.');
        }
        if (PHP_OS_FAMILY !== 'Windows') {
            if (!function_exists('posix_geteuid') || (fileperms($directory) & 0777) !== 0700 ||
                fileowner($directory) !== posix_geteuid()) {
                throw new DomainException('O diretório privado deve pertencer ao usuário atual e ter modo 0700.');
            }
        }

        return $directory . DIRECTORY_SEPARATOR . basename($path);
    }

    public static function open(string $database, bool $readOnly = false): PDO
    {
        $path = self::path($database);
        if (!self::exists($path)) {
            throw new RuntimeException('Não foi possível criar o arquivo SQLite exclusivo.');
        }
        foreach ([$path, $path . '-journal', $path . '-wal', $path . '-shm'] as $file) {
            // SQLite's rollback journal can disappear between a successful
            // exists/is_file probe and stat while another connection commits.
            // Use one no-follow metadata snapshot; absence is permitted only
            // for auxiliary files inside the already verified private directory.
            clearstatcache(true, $file);
            $info = @lstat($file);
            if ($info === false && $file !== $path) {
                if (!self::exists($file)) continue;
                clearstatcache(true, $file);
                $info = @lstat($file);
                if ($info === false && !self::exists($file)) continue;
            }
            if ($info === false || ($info['mode'] & 0170000) !== 0100000) {
                throw new DomainException('SQLite ou arquivo auxiliar não é um arquivo regular.');
            }
            if (PHP_OS_FAMILY !== 'Windows' && ($info['uid'] !== posix_geteuid() || $info['nlink'] !== 1 ||
                    ($info['mode'] & 0777) !== 0600)) {
                throw new DomainException('SQLite e arquivos auxiliares precisam ter modo 0600 e dono exclusivo.');
            }
        }

        $connection = new PDO('sqlite:' . $path, null, null, [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_TIMEOUT => 5,
            PDO::SQLITE_ATTR_OPEN_FLAGS => $readOnly ? PDO::SQLITE_OPEN_READONLY : PDO::SQLITE_OPEN_READWRITE,
        ]);
        $connection->exec('PRAGMA foreign_keys = ON');
        return $connection;
    }
}
