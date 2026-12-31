<?php
declare(strict_types=1);

namespace VpsControl;

use PDO;

final class SecurityAudit
{
    public const RETENTION_SECONDS = 30 * 86400;
    private const PRUNE_BATCH = 1000;

    public static function record(PDO $database, string $event, int $now, ?int $administrator = null, ?string $origin = null): void
    {
        $insert = $database->prepare(
            'INSERT INTO security_audit_events (administrator_id, event, occurred_at, origin_key) VALUES (?, ?, ?, ?)',
        );
        $insert->execute([$administrator, $event, $now, $origin]);
    }

    public static function recordMfa(PDO $database, string $event, int $now, int $administrator): void
    {
        // The local recovery CLI also supports installations waiting for migration 004.
        if (PanelDatabase::version($database) === 3) {
            $insert = $database->prepare(
                'INSERT INTO administrator_mfa_events (administrator_id, event, occurred_at) VALUES (?, ?, ?)',
            );
            $insert->execute([$administrator, $event, $now]);
            return;
        }
        self::record($database, $event, $now, $administrator);
    }

    public static function prune(PDO $database, int $now): int
    {
        $deleted = 0;
        do {
            $batch = PanelDatabase::write($database, static function () use ($database, $now): int {
                $delete = $database->prepare(
                    'DELETE FROM security_audit_events WHERE id IN
                     (SELECT id FROM security_audit_events WHERE occurred_at < ? ORDER BY occurred_at, id LIMIT ?)',
                );
                $delete->execute([$now - self::RETENTION_SECONDS, self::PRUNE_BATCH]);
                return $delete->rowCount();
            });
            $deleted += $batch;
        } while ($batch === self::PRUNE_BATCH);
        return $deleted;
    }
}
