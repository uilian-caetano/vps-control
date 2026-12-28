<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use OTPHP\TOTP;
use ParagonIE\ConstantTime\Base32;
use PDO;
use RuntimeException;

require_once __DIR__ . '/SecurityAudit.php';

final class Mfa
{
    private const PERIOD = 30;

    public function __construct(private PDO $database, private string $key)
    {
        if (strlen($key) !== SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES) {
            throw new RuntimeException('Chave de MFA inválida.');
        }
    }

    public static function readKey(string $path): string
    {
        self::checkKeyDirectory($path);
        clearstatcache(true, $path);
        $file = @lstat($path);
        if ($file === false || ($file['mode'] & 0170777) !== 0100400 || $file['nlink'] !== 1 ||
            $file['uid'] !== posix_geteuid() || $file['size'] !== SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES) {
            throw new DomainException('A chave deve ser um arquivo regular exclusivo com modo 0400.');
        }
        $key = @file_get_contents($path);
        if ($key === false || strlen($key) !== SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_KEYBYTES) {
            throw new DomainException('Não foi possível ler a chave de MFA.');
        }
        return $key;
    }

    public static function prepareKey(string $path): void
    {
        self::checkKeyDirectory($path);
        if (PanelDatabase::exists($path)) {
            self::readKey($path);
            return;
        }
        $key = sodium_crypto_aead_xchacha20poly1305_ietf_keygen();
        // Create with mode 0400 and retain the open write handle for initial provisioning.
        $mask = umask(0377);
        try {
            $file = @fopen($path, 'xb');
        } finally {
            umask($mask);
        }
        if ($file === false) {
            throw new DomainException('Não foi possível criar a chave de MFA com exclusividade.');
        }
        $written = fwrite($file, $key);
        $synced = $written === strlen($key) && fsync($file);
        fclose($file);
        if (!$synced) {
            unlink($path);
            throw new RuntimeException('Não foi possível gravar a chave de MFA.');
        }
    }

    private static function checkKeyDirectory(string $path): void
    {
        $directory = dirname($path);
        $public = realpath(__DIR__ . '/../public');
        if (!str_starts_with($path, '/') || realpath($directory) !== $directory || $directory === $public ||
            ($public !== false && str_starts_with($directory, $public . '/')) ||
            !preg_match('/\A[a-zA-Z0-9_-]+\.key\z/', basename($path)) ||
            (fileperms($directory) & 0777) !== 0700 || fileowner($directory) !== posix_geteuid()) {
            throw new DomainException('Informe um arquivo .key em diretório privado e canônico com modo 0700.');
        }
    }

    public function begin(int $administrator, string $tokenHash): void
    {
        $secret = $this->factor($administrator) === null
            ? $this->seal(Base32::encodeUpperUnpadded(random_bytes(20)), 'enrollment:' . $tokenHash)
            : null;
        $this->execute(
            'INSERT INTO administrator_mfa_challenges (token_hash, administrator_id, enrollment_secret) VALUES (?, ?, ?)',
            [$tokenHash, $administrator, $secret],
        );
    }

    public function enrollment(array $challenge): ?string
    {
        return $challenge['enrollment_secret'] === null ? null
            : $this->unseal($challenge['enrollment_secret'], 'enrollment:' . $challenge['token_hash']);
    }

    // Called inside an immediate transaction together with consumption of the challenge and session rotation.
    public function complete(array $challenge, string $code, bool $recovery, int $now): ?array
    {
        $id = (int) $challenge['mfa_administrator_id'];
        $factor = $this->factor($id);
        $secret = $this->enrollment($challenge);
        if ($secret !== null) {
            $step = $recovery || $factor !== null ? null : self::matchingStep($secret, $code, $now, -1);
            if ($step === null) {
                return null;
            }
            $this->execute('INSERT INTO administrator_totp VALUES (?, ?, ?)',
                [$id, $this->seal($secret, 'totp:' . $id), $step]);
            self::clearSessions($this->database, $id);
            $this->event($id, 'totp_enrolled', $now);
            return $this->replaceCodes($id);
        }
        if ($factor === null) {
            return null;
        }
        if (!$recovery) {
            return $this->useTotp($id, $factor, $code, $now) ? [] : null;
        }

        $normalized = strtolower(trim($code));
        if (!preg_match('/\A(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{8}){3})\z/', $normalized)) {
            return null;
        }
        $deleted = $this->execute('DELETE FROM administrator_recovery_codes WHERE administrator_id = ? AND code_hash = ?',
            [$id, hash('sha256', str_replace('-', '', $normalized))]);
        if ($deleted !== 1) {
            return null;
        }
        self::clearSessions($this->database, $id);
        $this->event($id, 'recovery_code_used', $now);
        return [];
    }

    // Consume a fresh TOTP atomically without replacing recovery codes.
    public function authorizeComponent(array $session, string $code, int $now): bool
    {
        return PanelDatabase::write($this->database, function () use ($session,$code,$now): bool {
            $id=(int)$session['administrator_id'];
            $query=$this->database->prepare('SELECT 1 FROM administrator_sessions WHERE token_hash=? AND administrator_id=? AND expires_at>?');
            $query->execute([$session['token_hash'],$id,$now]);
            $valid=$query->fetchColumn();
            $query->closeCursor();
            $factor=$this->factor($id);
            return $valid!==false && $factor!==null && $this->useTotp($id,$factor,$code,$now);
        });
    }

    public function renewCodes(array $session, string $code, int $now, ?string $origin = null): ?array
    {
        return PanelDatabase::write($this->database, function () use ($session, $code, $now, $origin): ?array {
            $id = (int) $session['administrator_id'];
            $query = $this->database->prepare(
                'SELECT recovery_failures FROM administrator_sessions
                 WHERE token_hash = ? AND administrator_id = ? AND expires_at > ?',
            );
            $query->execute([$session['token_hash'], $id, $now]);
            $failures = $query->fetchColumn();
            $query->closeCursor();
            $factor = $this->factor($id);
            if ($failures === false || (int) $failures >= 5 || $factor === null) {
                return null;
            }
            if (!$this->useTotp($id, $factor, $code, $now)) {
                $this->execute('UPDATE administrator_sessions SET recovery_failures = recovery_failures + 1 WHERE token_hash = ?',
                    [$session['token_hash']]);
                if ($origin !== null) {
                    SecurityAudit::record($this->database, 'recovery_codes_rejected', $now, $id, $origin);
                }
                return null;
            }
            $this->execute('UPDATE administrator_sessions SET recovery_failures = 0 WHERE token_hash = ?', [$session['token_hash']]);
            $this->event($id, 'recovery_codes_replaced', $now);
            return $this->replaceCodes($id);
        });
    }

    public static function recoverAdministrator(PDO $database, string $username, string $password, int $now): void
    {
        $hash = AdministratorBootstrap::passwordHash($password);
        PanelDatabase::write($database, static function () use ($database, $username, $password, $hash, $now): void {
            if (PanelDatabase::version($database) < 3) {
                throw new DomainException('Aplique a migração de MFA antes da recuperação.');
            }
            $statement = $database->prepare('SELECT id, password_hash FROM administrators WHERE username = ?');
            $statement->execute([AdministratorBootstrap::username($username)]);
            $administrator = $statement->fetch(PDO::FETCH_ASSOC);
            $statement->closeCursor();
            if ($administrator === false) {
                throw new DomainException('Administrador não encontrado.');
            }
            if (password_verify($password, $administrator['password_hash'])) {
                throw new DomainException('Informe uma senha diferente da atual.');
            }
            $id = (int) $administrator['id'];
            $statement = $database->prepare('UPDATE administrators SET password_hash = ? WHERE id = ?');
            $statement->execute([$hash, $id]);
            self::clearSessions($database, $id);
            foreach (['administrator_recovery_codes', 'administrator_totp'] as $table) {
                $statement = $database->prepare('DELETE FROM ' . $table . ' WHERE administrator_id = ?');
                $statement->execute([$id]);
            }
            SecurityAudit::recordMfa($database, 'cli_recovery', $now, $id);
        });
    }

    private function factor(int $id): ?array
    {
        $query = $this->database->prepare('SELECT encrypted_secret, last_step FROM administrator_totp WHERE administrator_id = ?');
        $query->execute([$id]);
        $factor = $query->fetch(PDO::FETCH_ASSOC);
        $query->closeCursor();
        return $factor === false ? null : $factor;
    }

    private function useTotp(int $id, array $factor, string $code, int $now): bool
    {
        $secret = $this->unseal($factor['encrypted_secret'], 'totp:' . $id);
        $step = self::matchingStep($secret, $code, $now, (int) $factor['last_step']);
        return $step !== null && $this->execute(
            'UPDATE administrator_totp SET last_step = ? WHERE administrator_id = ? AND last_step < ?', [$step, $id, $step],
        ) === 1;
    }

    private static function matchingStep(string $secret, string $code, int $now, int $lastStep): ?int
    {
        if (!preg_match('/\A[0-9]{6}\z/', $code)) {
            return null;
        }
        $totp = TOTP::createFromSecret($secret);
        $current = intdiv($now, self::PERIOD);
        // Compare all adjacent periods in order so a rare collision consumes the newest match.
        $match = null;
        foreach ([$current - 1, $current, $current + 1] as $step) {
            if ($step >= 0 && $totp->verify($code, $step * self::PERIOD)) {
                $match = $step;
            }
        }
        return $match !== null && $match > $lastStep ? $match : null;
    }

    private function replaceCodes(int $id): array
    {
        $this->execute('DELETE FROM administrator_recovery_codes WHERE administrator_id = ?', [$id]);
        $codes = [];
        for ($index = 0; $index < 8; $index++) {
            $code = bin2hex(random_bytes(16));
            $this->execute('INSERT INTO administrator_recovery_codes VALUES (?, ?)', [$id, hash('sha256', $code)]);
            $codes[] = strtoupper(implode('-', str_split($code, 8)));
        }
        return $codes;
    }

    private static function clearSessions(PDO $database, int $id): void
    {
        $statement = $database->prepare(
            'DELETE FROM administrator_sessions WHERE administrator_id = ? OR token_hash IN
             (SELECT token_hash FROM administrator_mfa_challenges WHERE administrator_id = ?)',
        );
        $statement->execute([$id, $id]);
    }

    private function event(int $id, string $event, int $now): void
    {
        SecurityAudit::recordMfa($this->database, $event, $now, $id);
    }

    private function execute(string $sql, array $parameters): int
    {
        $statement = $this->database->prepare($sql);
        $statement->execute($parameters);
        return $statement->rowCount();
    }

    private function seal(string $secret, string $context): string
    {
        $nonce = random_bytes(SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES);
        return base64_encode($nonce . sodium_crypto_aead_xchacha20poly1305_ietf_encrypt($secret, $context, $nonce, $this->key));
    }

    private function unseal(string $sealed, string $context): string
    {
        $data = base64_decode($sealed, true);
        $length = SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_NPUBBYTES;
        if ($data === false || strlen($data) < $length + SODIUM_CRYPTO_AEAD_XCHACHA20POLY1305_IETF_ABYTES) {
            throw new RuntimeException('Semente TOTP inválida.');
        }
        $secret = sodium_crypto_aead_xchacha20poly1305_ietf_decrypt(substr($data, $length), $context,
            substr($data, 0, $length), $this->key);
        if ($secret === false) {
            throw new RuntimeException('Semente TOTP indisponível.');
        }
        return $secret;
    }
}
