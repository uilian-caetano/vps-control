<?php
declare(strict_types=1);

namespace VpsControl;

use PDO;
use RuntimeException;

require_once __DIR__ . "/DisplayTime.php";

final class LocalHealth
{
    private const STATES = [
        'ok' => 'Disponível', 'offline' => 'Indisponível', 'timeout' => 'Tempo esgotado',
        'http' => 'Resposta HTTP inesperada', 'protocol' => 'Resposta inválida',
        'tls' => 'Falha na validação TLS', 'expired' => 'Certificado vencido',
        'config' => 'Verificar acesso à CA',
    ];

    public static function read(string $file, string $range, int $now): array
    {
        if (!is_file($file) || is_link($file) || (fileperms($file) & 0777) !== 0600) {
            throw new RuntimeException();
        }
        $db = new PDO('sqlite:' . $file, null, null, [
            PDO::SQLITE_ATTR_OPEN_FLAGS => PDO::SQLITE_OPEN_READONLY,
            PDO::ATTR_TIMEOUT => 1, PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        ]);
        $db->exec('PRAGMA trusted_schema=OFF');
        if ((int)$db->query('PRAGMA application_id')->fetchColumn() !== 0x56505348
            || (int)$db->query('PRAGMA user_version')->fetchColumn() !== 1) {
            throw new RuntimeException();
        }
        $end = intdiv($now, 60);
        $start = $end - Dashboard::WINDOWS[$range][0] + 1;
        $query = $db->prepare('SELECT minute,checked,outcome,expires,elapsed_ms FROM checks
            WHERE target=? AND minute BETWEEN ? AND ? AND checked<=? ORDER BY minute LIMIT 10080');
        $cards = [];
        foreach (['https', 'http'] as $target) {
            $query->execute([$target, $end - 10079, $end, $now]);
            $last = $since = $recovered = $failed = null;
            $total = $errors = 0;
            while ($row = $query->fetch(PDO::FETCH_NUM)) {
                [$minute, $checked, $outcome, $expires, $ms] = $row;
                if (!isset(self::STATES[$outcome])) {
                    throw new RuntimeException();
                }
                $bad = $outcome !== 'ok';
                if ($bad !== $failed) {
                    $since = $checked;
                    $recovered = $failed === true && !$bad;
                    $failed = $bad;
                }
                if ($minute >= $start) {
                    $total++;
                    $errors += (int)$bad;
                }
                $last = $checked;
            }
            if ($last === null) {
                continue;
            }
            $stale = $now - $last >= 180;
            $state = $stale ? 'Verificação atrasada' : self::STATES[$outcome];
            $event = '';
            if (!$stale && ($failed || $recovered)) {
                $event = ($failed ? 'Falha desde ' : 'Recuperado em ') . DisplayTime::format('d/m H:i', $since) . ' (Brasília)';
            }
            $certificate = '';
            $warning = $stale || $failed;
            if ($target === 'https' && $expires !== null) {
                $days = (int)ceil(($expires - $now) / 86400);
                $warning = $warning || $days <= 30;
                $level = $days <= 0 ? 'Vencido' : ($days <= 7 ? 'Crítico' : ($days <= 30 ? 'Atenção' : 'Válido'));
                $certificate = $level . ' · ' . DisplayTime::format('d/m/Y H:i', $expires) . ' (Brasília)';
                if ($days > 0) {
                    $certificate .= ' · ' . $days . ($days === 1 ? ' dia' : ' dias');
                }
            }
            $cards[strtoupper($target)] = compact('state','event','certificate','warning','total','errors','last','ms');
        }
        return $cards;
    }
}
