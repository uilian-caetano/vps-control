<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use PDO;
use RuntimeException;
use Throwable;

require_once __DIR__ . '/PanelDatabase.php';

final class AdministratorBootstrap
{
    private const HASH_OPTIONS = ['memory_cost' => 19456, 'time_cost' => 2, 'threads' => 1];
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

        return password_hash($password, PASSWORD_ARGON2ID, self::HASH_OPTIONS);
    }

    public static function passwordNeedsRehash(string $hash): bool
    {
        return password_needs_rehash($hash, PASSWORD_ARGON2ID, self::HASH_OPTIONS);
    }

    public static function checkAvailable(string $database): void
    {
        $path = PanelDatabase::path($database);
        if (PanelDatabase::exists($path)) {
            $connection = PanelDatabase::open($path, readOnly: true);
            if (PanelDatabase::version($connection) > 0) {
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
        $path = PanelDatabase::path($database);
        if (!PanelDatabase::exists($path)) {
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

        $connection = PanelDatabase::open($path);
        $connection->exec('BEGIN IMMEDIATE');
        try {
            if (PanelDatabase::version($connection) === 0) {
                $migration = file_get_contents(__DIR__ . '/../../database/migrations/001_initial_administrator.sql');
                if ($migration === false) {
                    throw new RuntimeException('Migração inicial indisponível.');
                }
                $connection->exec($migration);
                $connection->exec('PRAGMA application_id = ' . PanelDatabase::APPLICATION_ID);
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
}
