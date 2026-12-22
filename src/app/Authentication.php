<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use PDO;
use RuntimeException;
use Throwable;

final class Authentication
{
    public const IDLE_SECONDS = 1200;
    public const ABSOLUTE_SECONDS = 28800;
    private const PREAUTH_SECONDS = 600;
    // Fixed placeholder with the same cost as an administrator hash, not an account credential.
    private const DUMMY_HASH = '$argon2id$v=19$m=19456,t=2,p=1$VWs1eGpoZG96bFdRWWd6Tw$jQ05bRcCharVeoQ5QMvwqhgQFpwh1iQIujUUmOitb4E';

    public function __construct(private PDO $database, private ?Mfa $mfa = null)
    {
        if (PanelDatabase::version($database) !== ($mfa === null ? 2 : 3)) {
            throw new RuntimeException('Migração de sessões pendente.');
        }
    }

    public function session(?string $token, int $now): ?array
    {
        if ($token === null || preg_match('/\A[a-f0-9]{64}\z/', $token) !== 1) {
            return null;
        }
        $statement = $this->database->prepare(
            'SELECT s.token_hash, s.administrator_id, s.csrf_token, s.absolute_at, a.username
             FROM administrator_sessions s LEFT JOIN administrators a ON a.id = s.administrator_id
             WHERE s.token_hash = ? AND s.expires_at > ?
             AND (s.administrator_id IS NULL OR a.id IS NOT NULL)'
        );
        $statement->execute([hash('sha256', $token), $now]);
        $session = $statement->fetch(PDO::FETCH_ASSOC);
        return $session === false ? null : $session;
    }

    public function startAnonymous(int $now): array
    {
        $delete = $this->database->prepare('DELETE FROM administrator_sessions WHERE expires_at <= ?');
        $delete->execute([$now]);

        return $this->insertSession(null, $now + self::PREAUTH_SECONDS, $now + self::PREAUTH_SECONDS);
    }

    public function signIn(array $anonymous, string $username, string $password, int $now): ?array
    {
        if ($anonymous['administrator_id'] !== null) {
            return null;
        }
        try {
            $username = AdministratorBootstrap::username($username);
        } catch (DomainException) {
            $username = '';
        }

        $query = $this->database->prepare('SELECT id, password_hash FROM administrators WHERE username = ?');
        $query->execute([$username]);
        $administrator = $query->fetch(PDO::FETCH_ASSOC);
        $query->closeCursor();
        $storedHash = $administrator === false ? self::DUMMY_HASH : $administrator['password_hash'];
        if (!password_verify($password, $storedHash) || $administrator === false) {
            return null;
        }

        $hash = AdministratorBootstrap::passwordNeedsRehash($storedHash)
            ? AdministratorBootstrap::passwordHash($password)
            : $storedHash;

        $this->database->exec('BEGIN IMMEDIATE');
        try {
            $query = $this->database->prepare('SELECT password_hash FROM administrators WHERE id = ?');
            $query->execute([$administrator['id']]);
            $currentHash = $query->fetchColumn();
            $query->closeCursor();
            $anonymousOnly = $this->mfa === null ? '' :
                ' AND NOT EXISTS (SELECT 1 FROM administrator_mfa_challenges c WHERE c.token_hash = administrator_sessions.token_hash)';
            $delete = $this->database->prepare(
                'DELETE FROM administrator_sessions WHERE token_hash = ? AND administrator_id IS NULL AND expires_at > ?'
                . $anonymousOnly,
            );
            $delete->execute([$anonymous['token_hash'], $now]);
            if ($currentHash !== $storedHash || $delete->rowCount() !== 1) {
                $this->database->exec('ROLLBACK');
                return null;
            }

            if ($hash !== $storedHash) {
                $update = $this->database->prepare('UPDATE administrators SET password_hash = ? WHERE id = ?');
                $update->execute([$hash, $administrator['id']]);
            }
            $id = (int) $administrator['id'];
            if ($this->mfa === null) {
                $active = $this->insertSession($id, $now + self::IDLE_SECONDS, $now + self::ABSOLUTE_SECONDS);
            } else {
                $active = $this->insertSession(null, $now + self::PREAUTH_SECONDS, $now + self::PREAUTH_SECONDS);
                $this->mfa->begin($id, hash('sha256', $active['token']));
            }
            $this->database->exec('COMMIT');
            return $active;
        } catch (Throwable $error) {
            $this->database->exec('ROLLBACK');
            throw $error;
        }
    }

    public function challenge(array $session, int $now): ?array
    {
        $query = $this->database->prepare(
            'SELECT s.token_hash, s.csrf_token, c.administrator_id AS mfa_administrator_id, c.enrollment_secret, c.failures
             FROM administrator_sessions s JOIN administrator_mfa_challenges c ON s.token_hash = c.token_hash
             WHERE s.token_hash = ? AND s.administrator_id IS NULL AND s.expires_at > ?',
        );
        $query->execute([$session['token_hash'], $now]);
        $challenge = $query->fetch(PDO::FETCH_ASSOC);
        return $challenge === false ? null : $challenge;
    }

    public function verifyChallenge(array $session, string $code, bool $recovery, int $now): ?array
    {
        return PanelDatabase::write($this->database, function () use ($session, $code, $recovery, $now): ?array {
            $challenge = $this->challenge($session, $now);
            if ($challenge === null) {
                return null;
            }
            $codes = $this->mfa->complete($challenge, $code, $recovery, $now);
            if ($codes === null) {
                if ((int) $challenge['failures'] === 4) {
                    $this->revoke($challenge);
                } else {
                    $update = $this->database->prepare(
                        'UPDATE administrator_mfa_challenges SET failures = failures + 1 WHERE token_hash = ?',
                    );
                    $update->execute([$challenge['token_hash']]);
                }
                return null;
            }

            $this->revoke($challenge);
            $active = $this->insertSession((int) $challenge['mfa_administrator_id'], $now + self::IDLE_SECONDS,
                $now + self::ABSOLUTE_SECONDS);
            return $active + ['recovery_codes' => $codes];
        });
    }

    public function touch(array $session, int $now): bool
    {
        $update = $this->database->prepare(
            'UPDATE administrator_sessions SET expires_at = MIN(absolute_at, ?)
             WHERE token_hash = ? AND administrator_id IS NOT NULL AND expires_at > ?'
        );
        $update->execute([$now + self::IDLE_SECONDS, $session['token_hash'], $now]);
        return $update->rowCount() === 1;
    }

    public function revoke(array $session): void
    {
        $delete = $this->database->prepare('DELETE FROM administrator_sessions WHERE token_hash = ?');
        $delete->execute([$session['token_hash']]);
    }

    public function revokeOtherSessions(array $session): void
    {
        $delete = $this->database->prepare(
            'DELETE FROM administrator_sessions WHERE administrator_id = ? AND token_hash <> ?'
        );
        $delete->execute([$session['administrator_id'], $session['token_hash']]);
    }

    private function insertSession(?int $administrator, int $expiry, int $absolute): array
    {
        $token = bin2hex(random_bytes(32));
        $csrf = bin2hex(random_bytes(32));
        $statement = $this->database->prepare(
            'INSERT INTO administrator_sessions (token_hash, administrator_id, csrf_token, expires_at, absolute_at)
             VALUES (?, ?, ?, ?, ?)'
        );
        $statement->execute([hash('sha256', $token), $administrator, $csrf, $expiry, $absolute]);

        return ['token' => $token, 'csrf_token' => $csrf];
    }
}
