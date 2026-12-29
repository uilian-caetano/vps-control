<?php
declare(strict_types=1);

namespace VpsControl;

use PDO;
use RuntimeException;

require_once __DIR__ . "/DisplayTime.php";

final class Dashboard
{
    public const WINDOWS = ['1h' => [60, 1], '24h' => [1440, 10], '7d' => [10080, 60]];
    public const LABELS = ['CPU', 'Memória RAM', 'Swap', 'Disco raiz'];
    private const DELAY = 180;

    private static function percent(?array $value): ?float
    {
        $total = $value['total_bytes'] ?? 0;
        $used = $value['used_bytes'] ?? null;
        return $total > 0 && $used !== null && $used >= 0 && $used <= $total ? 100 * $used / $total : null;
    }

    public static function read(string $file, string $range, int $now): array
    {
        if (!isset(self::WINDOWS[$range]) || !is_file($file) || is_link($file)
            || (fileperms($file) & 0777) !== 0600) {
            throw new RuntimeException();
        }
        $db = new PDO('sqlite:' . $file, null, null, [
            PDO::SQLITE_ATTR_OPEN_FLAGS => PDO::SQLITE_OPEN_READONLY,
            PDO::ATTR_TIMEOUT => 1, PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        ]);
        $db->exec('PRAGMA trusted_schema=OFF');
        if ((int)$db->query('PRAGMA application_id')->fetchColumn() !== 0x5650534D
            || (int)$db->query('PRAGMA user_version')->fetchColumn() !== 1) {
            throw new RuntimeException();
        }
        [$minutes, $width] = self::WINDOWS[$range];
        $end = intdiv($now, 60);
        $start = $end - $minutes + 1;
        $points = array_fill(0, 4, array_fill(0, intdiv($minutes, $width), null));
        $last = $sample = $high = $resolved = $resumed = null;
        $rows = $db->prepare('SELECT minute,sampled_at,payload FROM samples
            WHERE minute BETWEEN ? AND ? AND sampled_at <= ? ORDER BY minute LIMIT 10080');
        $rows->execute([$end - 10079, $end, $now]);
        // Reconstruct one episode per condition independently of the chart range.
        while ($row = $rows->fetch(PDO::FETCH_NUM)) {
            [$minute, $time, $json] = $row;
            $sample = json_decode($json, true, 16, JSON_THROW_ON_ERROR);
            if (($sample['version'] ?? null) !== 1 || ($sample['sampled_at'] ?? null) !== $time) {
                throw new RuntimeException();
            }
            if ($last !== null && $time - $last >= self::DELAY) {
                $resumed = $time;
            }
            $last = $time;
            $disk = self::percent($sample['root_filesystem'] ?? null);
            if ($disk !== null && $disk >= 90) {
                $high ??= $time;
            } elseif ($disk !== null && $disk < 85 && $high !== null) {
                $resolved = $time;
                $high = null;
            }
            $values = [$sample['cpu_percent'] ?? null, self::percent($sample['memory'] ?? null),
                self::percent($sample['swap'] ?? null), $disk];
            $latest = $values;
            if ($minute < $start) {
                continue;
            }
            $bucket = intdiv($minute - $start, $width);
            foreach ($values as $i => $value) {
                if ($value !== null && (is_int($value) || is_float($value)) && $value >= 0 && $value <= 100) {
                    $points[$i][$bucket] = max($points[$i][$bucket] ?? 0, $value);
                }
            }
        }
        if ($last === null) {
            throw new RuntimeException();
        }
        $stale = $now - $last >= self::DELAY;
        $alerts = [];
        if ($stale) {
            $alerts[] = 'Coleta atrasada há ' . intdiv($now - $last, 60) . ' min';
        } elseif ($resumed !== null) {
            $alerts[] = 'Coleta retomada em ' . DisplayTime::format('d/m H:i', $resumed) . ' (Brasília)';
        }
        if ($high !== null) {
            $alerts[] = 'Disco em alerta desde ' . DisplayTime::format('d/m H:i', $high) . ' (Brasília)';
        } elseif ($resolved !== null) {
            $alerts[] = 'Disco normalizado em ' . DisplayTime::format('d/m H:i', $resolved) . ' (Brasília)';
        }
        if ($disk === null) {
            $alerts[] = 'Leitura do disco indisponível';
        }
        unset($sample['cpu_baseline']);
        return compact('latest', 'points', 'sample', 'last', 'alerts', 'stale', 'start', 'width', 'high');
    }
}
