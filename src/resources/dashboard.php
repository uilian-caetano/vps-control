<?php
declare(strict_types=1);

require_once __DIR__ . "/../app/DisplayTime.php";

use VpsControl\Dashboard;

require_once __DIR__ . '/../app/Dashboard.php';

require_once __DIR__ . '/health.php';

function chart(array $series, string $label, int $start, int $width): string
{
    $count = count($series);
    $svg = '<svg role="img" aria-label="' . html($label) . ' em porcentagem" viewBox="0 0 500 122">'
        . '<path stroke="#e3e9f1" stroke-dasharray="4 4" d="M30 10H496M30 60H496M30 110H496"/>'
        . '<g fill="#63738a" font-size="12"><text y="14">100</text><text y="64">50</text><text y="114">0</text></g>';
    $line = '';
    $connected = false;
    foreach ($series as $index => $value) {
        if ($value === null) {
            $connected = false;
            continue;
        }
        $x = round(30 + 466 * $index / ($count - 1), 2);
        $y = round(110 - $value, 2);
        $line .= ($connected ? 'L' : 'M') . "$x $y ";
        $connected = true;
        $tip = \VpsControl\DisplayTime::format('d/m H:i', ($start + $index * $width) * 60) . ' (Brasília) · ' . round($value, 1) . '%';
        $radius = ($series[$index - 1] ?? $series[$index + 1] ?? null) === null ? 3 : 1.3;
        $svg .= "<circle cx='$x' cy='$y' r='$radius' fill='currentColor'><title>$tip</title></circle>";
    }
    return $svg . "<path d='$line' fill='none' stroke='currentColor' stroke-width='2.5' stroke-linejoin='round'/></svg>";
}

function dashboardContent(string $range): void
{
    try {
        $file = getenv('VPS_CONTROL_METRICS', true) ?: '/var/lib/vps-control-metrics/metrics.sqlite3';
        $now = time();
        $data = Dashboard::read($file, $range, $now);
        $sample = $data['sample'];
        $uptime = $sample['uptime_seconds'] ?? null;
        $load = $sample['load_average'] ?? null;
        $inodes = $sample['root_filesystem']['inodes']['free'] ?? null;
        $warning = $data['stale'] || $data['high'] !== null;
        $stamp = \VpsControl\DisplayTime::format('d/m/Y H:i:s', $data['last']);
        $step = $data['width'];
        $format = $range === '1h' ? 'H:i' : 'd/m H:i';
?>
<div class="row meta"><span class="<?= $data['stale'] ? 'warn' : 'live' ?>">● Última coleta <?= $stamp ?> (Brasília)</span>
<span>Pico por intervalo de <?= $step ?> min · Escala em %</span></div>
<section class="grid" aria-label="Histórico">
<?php foreach (Dashboard::LABELS as $i => $label):
    $value = $data['latest'][$i];
    $capacity = $sample[['', 'memory', 'swap', 'root_filesystem'][$i]] ?? null;
?>
<article>
<div class="row"><h2><?= $label ?></h2><span class="unit"><?php
if ($capacity !== null) {
    echo number_format($capacity['used_bytes']/1048576, 0, ',', '.') . ' de '
        . number_format($capacity['total_bytes']/1048576, 0, ',', '.') . ' MiB';
} else {
    echo $i === 0 ? 'Por intervalo' : 'Sem leitura';
} ?></span></div>
<strong><?= $value === null ? '—' : number_format($value, 1, ',', '.') . '%' ?></strong>
<?= chart($data['points'][$i], $label, $data['start'], $step) ?>
<div class="row axis"><span><?= \VpsControl\DisplayTime::format($format, $data['start']*60) ?></span><span><?= \VpsControl\DisplayTime::format($format, $now) ?> (Brasília)</span></div>
</article>
<?php endforeach ?>
</section>
<section class="grid lower">
<article><h2>Alertas locais</h2>
<?php foreach ($data['alerts'] ?: ['Nenhum alerta ativo'] as $message): ?>
<p class="<?= $warning ? 'warn' : 'live' ?>">● <?= html($message) ?></p>
<?php endforeach ?>
<small>Disco em alerta a partir de 90%, normalizado abaixo de 85%. Atraso após 3 minutos sem coleta.</small></article>
<article><h2>Sistema</h2>
<p class="row">Em atividade <b><?= $uptime === null ? '—' : intdiv((int)$uptime,86400).' d '.gmdate('H:i',(int)$uptime) ?></b></p>
<p class="row">Carga · 1 / 5 / 15 min <b><?= $load === null ? '—' : html(implode(' / ', $load)) ?></b></p>
<p class="row">Inodes livres <b><?= $inodes === null ? '—' : number_format($inodes,0,',','.') ?></b></p></article>
</section>
<?php
    } catch (Throwable $error) {
        echo '<article role="status"><h2>Métricas indisponíveis</h2><p>Aguardando uma coleta válida. A sessão continua disponível.</p></article>';
    }
    healthContent($range);
}
