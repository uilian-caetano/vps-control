<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use PDO;

final class AttemptLimiter
{
    public const WINDOW_SECONDS = 300;
    private const PASSWORD_ACCOUNT = 10;
    private const FACTOR_ACCOUNT = 10;
    private const ORIGIN = 24;
    private const GLOBAL_LIMIT = 80;
    private const FORM_ORIGIN = 40;
    private const FORM_GLOBAL = 160;

    private string $privacyKey;

    public function __construct(private PDO $database, string $mfaKey)
    {
        $this->privacyKey = hash_hmac('sha256', 'vps-control/auth-budget/v1', $mfaKey, true);
    }

    public function origin(string $address): string
    {
        if (filter_var($address, FILTER_VALIDATE_IP) === false) {
            throw new DomainException('Endereço da conexão indisponível.');
        }
        $bytes = inet_pton($address);
        if (str_starts_with($bytes, str_repeat("\0", 10) . "\xff\xff")) {
            $bytes = substr($bytes, 12);
        }
        // Preserve IPv4 addresses and group IPv6 privacy addresses by /64.
        if (strlen($bytes) === 16) {
            $bytes = substr($bytes, 0, 8);
        }
        return hash_hmac('sha256', 'origin:' . $bytes, $this->privacyKey);
    }

    public function password(string $username, string $origin, int $now): int
    {
        try {
            $username = AdministratorBootstrap::username($username);
        } catch (DomainException) {
            $username = '';
        }
        return $this->reserve($origin, $now, [
            'global' => ['', self::GLOBAL_LIMIT], 'origin' => [$origin, self::ORIGIN],
            'password_account' => [$this->account($username), self::PASSWORD_ACCOUNT],
        ]);
    }

    public function factor(string $username, string $origin, int $now, int $administrator): int
    {
        return $this->reserve($origin, $now, [
            'global' => ['', self::GLOBAL_LIMIT], 'origin' => [$origin, self::ORIGIN],
            'factor_account' => [$this->account($username), self::FACTOR_ACCOUNT],
        ], $administrator);
    }

    public function form(string $origin, int $now): int
    {
        return $this->reserve($origin, $now, [
            'form_global' => ['', self::FORM_GLOBAL], 'form_origin' => [$origin, self::FORM_ORIGIN],
        ]);
    }

    private function account(string $username): string
    {
        return hash_hmac('sha256', 'account:' . $username, $this->privacyKey);
    }

    private function reserve(string $origin, int $now, array $budgets, ?int $administrator = null): int
    {
        return PanelDatabase::write($this->database, function () use ($origin, $now, $budgets, $administrator): int {
            $expire = $this->database->prepare('DELETE FROM authentication_budgets WHERE expires_at <= ?');
            $expire->execute([$now]);
            $lookup = $this->database->prepare(
                'SELECT expires_at, attempts FROM authentication_budgets WHERE scope = ? AND subject_key = ?',
            );
            $allowed = [];
            $retry = 0;
            $reached = false;
            foreach ($budgets as $scope => [$subject, $limit]) {
                $lookup->execute([$scope, $subject]);
                $current = $lookup->fetch(PDO::FETCH_ASSOC);
                $lookup->closeCursor();
                $expires = $current === false ? $now + self::WINDOW_SECONDS : (int) $current['expires_at'];
                $attempts = $current === false ? 0 : (int) $current['attempts'];
                if ($attempts >= $limit) {
                    $retry = max($retry, $expires - $now);
                }
                $reached = $reached || $attempts + 1 === $limit;
                $allowed[] = [$scope, $subject, $expires, $attempts + 1];
            }
            if ($retry > 0) {
                return $retry;
            }

            $upsert = $this->database->prepare(
                'INSERT INTO authentication_budgets (scope, subject_key, expires_at, attempts) VALUES (?, ?, ?, ?)
                 ON CONFLICT (scope, subject_key) DO UPDATE SET attempts = excluded.attempts',
            );
            foreach ($allowed as $reservation) {
                $upsert->execute($reservation);
            }
            if ($reached) {
                SecurityAudit::record($this->database, 'limit_reached', $now, $administrator, $origin);
            }
            return 0;
        });
    }
}
