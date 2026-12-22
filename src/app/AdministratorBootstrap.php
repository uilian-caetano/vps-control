<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use PDO;
use RuntimeException;
use Throwable;

final class AdministratorBootstrap
{
    private const APPLICATION_ID = 0x56505343;
    private const SCHEMA_VERSION = 1;

    public static function username(string $name): string
    {
        if (!preg_match('/\A[a-zA-Z][a-zA-Z0-9_.-]{2,63}\z/', $name)) {
            throw new DomainException('Use de 3 a 64 caracteres ASCII no nome, começando por letra.');
        }

        return strtolower($name);
    }

    public static function passwordHash(string $password): string
    {
        if (strlen($password) > 512 || preg_match('/\A[^\x00-\x1f\x7f]{15,128}\z/u', $password) !== 1) {
            throw new DomainException('Use de 15 a 128 caracteres UTF-8, sem caracteres de controle.');
        }
        if (!in_array('argon2id', password_algos(), true)) {
            throw new RuntimeException('Argon2id indisponível neste PHP.');
        }

        return password_hash($password, PASSWORD_ARGON2ID, [
            'memory_cost' => 19456,
            'time_cost' => 2,
            'threads' => 1,
        ]);
    }

    public static function checkAvailable(string $database): void
    {
        $path = self::databasePath($database);
        if (self::exists($path)) {
            $connection = self::connect($path, readOnly: true);
            if (self::schemaVersion($connection) === self::SCHEMA_VERSION) {
                self::requireUninitialized($connection);
            }
        }
    }

    public static function create(string $database, string $name, string $hash): void
    {
        $name = self::username($name);
        if (password_get_info($hash)['algoName'] !== 'argon2id') {
            throw new DomainException('O administrador exige um hash Argon2id.');
        }

        self::checkAvailable($database);
        $path = self::databasePath($database);
        if (!self::exists($path)) {
            $oldMask = umask(0077);
            try {
                $file = @fopen($path, 'xb');
                if ($file !== false) {
                    fclose($file);
                }
            } finally {
                umask($oldMask);
            }
        }

        $connection = self::connect($path);
        $connection->exec('BEGIN IMMEDIATE');
        try {
            if (self::schemaVersion($connection) === 0) {
                $migration = file_get_contents(__DIR__ . '/../../database/migrations/001_initial_administrator.sql');
                if ($migration === false) {
                    throw new RuntimeException('Migração inicial indisponível.');
                }
                $connection->exec($migration);
                $connection->exec('PRAGMA application_id = ' . self::APPLICATION_ID);
                $connection->exec('PRAGMA user_version = ' . self::SCHEMA_VERSION);
            }

            self::requireUninitialized($connection);
            $timestamp = gmdate('Y-m-d\TH:i:s\Z');
            $statement = $connection->prepare(
                'INSERT INTO administrators (username, password_hash, created_at) VALUES (?, ?, ?)'
            );
            $statement->execute([$name, $hash, $timestamp]);
            $statement = $connection->prepare(
                'INSERT INTO administrator_bootstrap (singleton, completed_at) VALUES (1, ?)'
            );
            $statement->execute([$timestamp]);
            $connection->exec('COMMIT');
        } catch (Throwable $error) {
            $connection->exec('ROLLBACK');
            throw $error;
        }
    }

    private static function requireUninitialized(PDO $connection): void
    {
        $closed = $connection->query(
            'SELECT EXISTS(SELECT 1 FROM administrator_bootstrap) OR EXISTS(SELECT 1 FROM administrators)'
        )->fetchColumn();
        if ((int) $closed === 1) {
            throw new DomainException('O bootstrap do administrador já foi concluído.');
        }
    }

    private static function schemaVersion(PDO $connection): int
    {
        $applicationId = (int) $connection->query('PRAGMA application_id')->fetchColumn();
        $version = (int) $connection->query('PRAGMA user_version')->fetchColumn();
        if ($applicationId === self::APPLICATION_ID && $version === self::SCHEMA_VERSION) {
            return $version;
        }
        if ($applicationId === 0 && $version === 0 &&
            (int) $connection->query('SELECT COUNT(*) FROM sqlite_master')->fetchColumn() === 0) {
            return 0;
        }

        throw new DomainException('Banco existente com esquema desconhecido ou incompatível.');
    }

    private static function exists(string $path): bool
    {
        clearstatcache(true, $path);
        return file_exists($path) || is_link($path);
    }

    private static function databasePath(string $path): string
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

    private static function connect(string $path, bool $readOnly = false): PDO
    {
        if (!self::exists($path)) {
            throw new RuntimeException('Não foi possível criar o arquivo SQLite exclusivo.');
        }
        foreach ([$path, $path . '-journal', $path . '-wal', $path . '-shm'] as $file) {
            if (!self::exists($file)) {
                continue;
            }
            if (is_link($file) || !is_file($file)) {
                throw new DomainException('SQLite ou arquivo auxiliar não é um arquivo regular.');
            }
            if (PHP_OS_FAMILY !== 'Windows') {
                $info = stat($file);
                if ($info === false || $info['uid'] !== posix_geteuid() || $info['nlink'] !== 1 ||
                    ($info['mode'] & 0777) !== 0600) {
                    throw new DomainException('SQLite e arquivos auxiliares precisam ter modo 0600 e dono exclusivo.');
                }
            }
        }

        return new PDO('sqlite:' . $path, null, null, [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_TIMEOUT => 5,
            PDO::SQLITE_ATTR_OPEN_FLAGS => $readOnly ? PDO::SQLITE_OPEN_READONLY : PDO::SQLITE_OPEN_READWRITE,
        ]);
    }
}
