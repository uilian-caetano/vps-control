<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use PDO;
use RuntimeException;

final class Authentication
{
    public const IDLE_SECONDS = 1200;
    public const ABSOLUTE_SECONDS = 28800;
    private const PREAUTH_SECONDS = 600;
    private const PASSWORD_RETRY_SECONDS = 20;
    // Fixed placeholder with the same cost as an administrator hash, not an account credential.
    private const DUMMY_HASH = '$argon2id$v=19$m=19456,t=2,p=1$VWs1eGpoZG96bFdRWWd6Tw$jQ05bRcCharVeoQ5QMvwqhgQFpwh1iQIujUUmOitb4E';
    private bool $audit;

    public function __construct(private PDO $database, private ?Mfa $mfa = null)
    {
        $version = PanelDatabase::version($database);
        if (!in_array($version, $mfa === null ? [2] : [3, 4, 5, 6], true)) {
            throw new RuntimeException('Migração de sessões pendente.');
        }
        $this->audit = $version >= 4;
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

    public function signIn(array $anonymous, string $username, string $password, int $now, ?string $origin = null, ?string $anonymousToken = null): ?array
    {
        if ($anonymous['administrator_id'] !== null) {
            return null;
        }
        $pendingToken=null;
        if ($this->mfa !== null && $anonymousToken !== null) {
            if (!hash_equals($anonymous['token_hash'],hash('sha256',$anonymousToken))) return null;
            $pendingToken=$this->mfa->pendingToken($anonymousToken,$anonymous['csrf_token']);
            if ($pendingToken===null) return null;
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
        $id = $administrator === false ? null : (int) $administrator['id'];
        if (!password_verify($password, $storedHash) || $administrator === false) {
            $this->auditEvent('password_rejected', $now, $id, $origin);
            return null;
        }

        $hash = AdministratorBootstrap::passwordNeedsRehash($storedHash)
            ? AdministratorBootstrap::passwordHash($password)
            : $storedHash;

        $active = PanelDatabase::write($this->database, function () use ($id, $now, $anonymous, $storedHash, $hash, $origin, $pendingToken): ?array {
            $query = $this->database->prepare('SELECT password_hash FROM administrators WHERE id = ?');
            $query->execute([$id]);
            $currentHash = $query->fetchColumn();
            $query->closeCursor();
            if ($currentHash !== $storedHash) {
                return null;
            }
            $anonymousOnly = $this->mfa === null ? '' :
                ' AND NOT EXISTS (SELECT 1 FROM administrator_mfa_challenges c WHERE c.token_hash = administrator_sessions.token_hash)';
            $delete = $this->database->prepare(
                'DELETE FROM administrator_sessions WHERE token_hash = ? AND administrator_id IS NULL AND expires_at > ?'
                . $anonymousOnly,
            );
            $delete->execute([$anonymous['token_hash'], $now]);
            if ($delete->rowCount() !== 1) {
                return null;
            }

            if ($hash !== $storedHash) {
                $update = $this->database->prepare('UPDATE administrators SET password_hash = ? WHERE id = ?');
                $update->execute([$hash, $id]);
            }
            if ($this->mfa === null) {
                $active = $this->insertSession($id, $now + self::IDLE_SECONDS, $now + self::ABSOLUTE_SECONDS);
            } else {
                $active = $this->insertSession(null, $now + self::PREAUTH_SECONDS, $now + self::PREAUTH_SECONDS,$pendingToken);
                $this->mfa->begin($id, hash('sha256', $active['token']));
            }
            $this->auditEvent('password_accepted', $now, $id, $origin);
            return $active;
        });
        if ($active === null && $pendingToken!==null && $anonymousToken!==null) {
            // A parallel request may have already committed the rotation
            // while this request was verifying the same password.
            $retry=$this->retryPassword($anonymousToken,$anonymous['csrf_token'],$username,$password,$now);
            if ($retry!==null) return ['token'=>$retry['token'],'csrf_token'=>$retry['challenge']['csrf_token']];
        }
        if ($active === null) {
            $this->auditEvent('password_rejected', $now, $id, $origin);
        }
        return $active;
    }

    // A retry is eligible only if the old anonymous cookie was revoked and
    // the exact HMAC-derived pending token has a live challenge created
    // within the narrow retry window. Never revive the anonymous cookie.
    private function retryCandidate(string $anonymousToken,string $csrf,int $now): ?array
    {
        if ($this->mfa===null) return null;
        $token=$this->mfa->pendingToken($anonymousToken,$csrf);
        if ($token===null || $this->session($anonymousToken,$now)!==null) return null;
        $pending=$this->session($token,$now);
        if ($pending===null||$pending['administrator_id']!==null
            ||(int)$pending['absolute_at']-$now<self::PREAUTH_SECONDS-self::PASSWORD_RETRY_SECONDS
            ||(int)$pending['absolute_at']-$now>self::PREAUTH_SECONDS) return null;
        $challenge=$this->challenge($pending,$now);
        return $challenge===null?null:['token'=>$token,'challenge'=>$challenge];
    }

    public function canRetryPassword(string $anonymousToken,string $csrf,int $now): bool
    {
        return $this->retryCandidate($anonymousToken,$csrf,$now)!==null;
    }

    // The original cookie remains revoked. Only the exact derived pending
    // challenge, same administrator and newly verified correct password
    // can recover its pending cookie. No new session or MFA consumption.
    public function retryPassword(string $anonymousToken,string $csrf,string $username,string $password,int $now): ?array
    {
        $candidate=$this->retryCandidate($anonymousToken,$csrf,$now);
        if ($candidate===null) return null;
        $challenge=$candidate['challenge'];
        try {$username=AdministratorBootstrap::username($username);}catch(DomainException){return null;}
        if (!hash_equals($challenge['username'],$username)) return null;
        $query=$this->database->prepare('SELECT password_hash FROM administrators WHERE id=? AND username=?');
        $query->execute([(int)$challenge['mfa_administrator_id'],$username]);
        $hash=$query->fetchColumn();$query->closeCursor();
        if (!is_string($hash)||!password_verify($password,$hash)) return null;
        // Recheck after expensive verification; a consumed or revoked
        // challenge cannot be reissued or used to obtain an admin session.
        return $this->retryCandidate($anonymousToken,$csrf,$now)===$candidate?$candidate:null;
    }

    public function challenge(array $session, int $now): ?array
    {
        $query = $this->database->prepare(
            'SELECT s.token_hash, s.csrf_token, c.administrator_id AS mfa_administrator_id, c.enrollment_secret, c.failures, a.username
             FROM administrator_sessions s JOIN administrator_mfa_challenges c ON s.token_hash = c.token_hash
             JOIN administrators a ON a.id = c.administrator_id
             WHERE s.token_hash = ? AND s.administrator_id IS NULL AND s.expires_at > ?',
        );
        $query->execute([$session['token_hash'], $now]);
        $challenge = $query->fetch(PDO::FETCH_ASSOC);
        return $challenge === false ? null : $challenge;
    }

    public function verifyChallenge(array $session, string $code, bool $recovery, int $now, ?string $origin = null): ?array
    {
        return PanelDatabase::write($this->database, function () use ($session, $code, $recovery, $now, $origin): ?array {
            $challenge = $this->challenge($session, $now);
            if ($challenge === null) {
                return null;
            }
            $id = (int) $challenge['mfa_administrator_id'];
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
                $this->auditEvent($recovery ? 'recovery_rejected' : 'mfa_rejected', $now, $id, $origin);
                return null;
            }

            $this->revoke($challenge);
            $active = $this->insertSession($id, $now + self::IDLE_SECONDS,
                $now + self::ABSOLUTE_SECONDS);
            $this->auditEvent('mfa_accepted', $now, $id, $origin);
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

    public function revoke(array $session): bool
    {
        $delete = $this->database->prepare('DELETE FROM administrator_sessions WHERE token_hash = ?');
        $delete->execute([$session['token_hash']]);
        return $delete->rowCount() === 1;
    }

    public function signOut(array $session, int $now, string $origin): void
    {
        PanelDatabase::write($this->database, function () use ($session, $now, $origin): void {
            if ($this->revoke($session) && $session['administrator_id'] !== null) {
                $this->auditEvent('logout', $now, (int) $session['administrator_id'], $origin);
            }
        });
    }

    public function revokeOtherSessions(array $session, int $now, ?string $origin = null): void
    {
        PanelDatabase::write($this->database, function () use ($session, $now, $origin): void {
            $delete = $this->database->prepare(
                'DELETE FROM administrator_sessions WHERE administrator_id = ? AND token_hash <> ?
                 AND EXISTS (SELECT 1 FROM administrator_sessions AS current
                    WHERE current.token_hash = ? AND current.administrator_id = ? AND current.expires_at > ?)',
            );
            $delete->execute([$session['administrator_id'], $session['token_hash'], $session['token_hash'],
                $session['administrator_id'], $now]);
            $this->auditEvent('sessions_revoked', $now, (int) $session['administrator_id'], $origin);
        });
    }

    private function auditEvent(string $event, int $now, ?int $administrator, ?string $origin): void
    {
        if ($this->audit) {
            SecurityAudit::record($this->database, $event, $now, $administrator, $origin);
        }
    }

    private function insertSession(?int $administrator, int $expiry, int $absolute, ?string $pendingToken=null): array
    {
        $token = $pendingToken ?? bin2hex(random_bytes(32));
        $csrf = bin2hex(random_bytes(32));
        $statement = $this->database->prepare(
            'INSERT INTO administrator_sessions (token_hash, administrator_id, csrf_token, expires_at, absolute_at)
             VALUES (?, ?, ?, ?, ?)'
        );
        $statement->execute([hash('sha256', $token), $administrator, $csrf, $expiry, $absolute]);

        return ['token' => $token, 'csrf_token' => $csrf];
    }
}
