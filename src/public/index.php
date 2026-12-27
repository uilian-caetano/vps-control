<?php
declare(strict_types=1);

function esc(string $s): string { return htmlspecialchars($s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
function fmt(?float $n, string $unit = '%'): string {
    return $n === null ? 'Indisponível' : number_format($n, 1, ',', '.') . ' ' . $unit;
}
function percent(float $part, float $total): ?float {
    return $total > 0 ? max(0.0, min(100.0, 100.0 * $part / $total)) : null;
}
function cpuSample(): ?array {
    $raw = @file_get_contents('/proc/stat');
    if ($raw === false || !preg_match('/^cpu\s+([0-9 \t]+)$/m', $raw, $m)) return null;
    $v = array_map('intval', preg_split('/\s+/', trim($m[1])));
    if (count($v) < 5) return null;
    return [array_sum(array_slice($v, 0, 8)), $v[3] + $v[4]];
}
function cpuUsage(): ?float {
    $a = cpuSample();
    usleep(150000);
    $b = cpuSample();
    if ($a === null || $b === null) return null;
    $total = $b[0] - $a[0];
    return percent($total - ($b[1] - $a[1]), $total);
}
function memoryInfo(): array {
    $raw = @file_get_contents('/proc/meminfo');
    $result = [];
    if ($raw !== false) {
        preg_match_all('/^(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)\s+kB$/m', $raw, $matches, PREG_SET_ORDER);
        foreach ($matches as $m) $result[$m[1]] = (int)$m[2] / 1024;
    }
    return $result;
}
function agentOnline(): bool {
    $s = @stream_socket_client('unix:///run/vps-control/agent.sock', $errno, $error, 0.5);
    if ($s === false) return false;
    try {
        stream_set_timeout($s, 1);
        $id = vsprintf('%s%s-%s-%s-%s-%s%s%s', str_split(bin2hex(random_bytes(16)), 4));
        $msg = json_encode(['version'=>1,'request_id'=>$id,'operation'=>'ping','params'=>(object)[]]) . "\n";
        if (fwrite($s, $msg) !== strlen($msg)) return false;
        $line = fgets($s, 8193);
        if ($line === false || !str_ends_with($line, "\n")) return false;
        $r = json_decode($line, true);
        return is_array($r) && ($r['version'] ?? null) === 1 && ($r['request_id'] ?? null) === $id &&
               ($r['ok'] ?? false) === true && ($r['result']['status'] ?? '') === 'ok';
    } finally { fclose($s); }
}
$mem = memoryInfo();
$ram = $mem['MemTotal'] ?? null;
$used = $ram !== null && isset($mem['MemAvailable']) ? max(0, $ram - $mem['MemAvailable']) : null;
$swap = $mem['SwapTotal'] ?? null;
$swapUsed = $swap !== null && isset($mem['SwapFree']) ? max(0, $swap - $mem['SwapFree']) : null;
$disk = @disk_total_space('/');
$free = @disk_free_space('/');
$uptime = @file_get_contents('/proc/uptime');
$days = $uptime === false ? null : (float)explode(' ', $uptime)[0] / 86400;
$load = sys_getloadavg();
$version = trim((string)@file_get_contents(dirname(__DIR__) . '/VERSION'));
$build = trim((string)@file_get_contents(dirname(__DIR__) . '/BUILD'));
$cards = [
    ['CPU (amostra de 150 ms)',fmt(cpuUsage())],
    ['RAM estimada em uso',fmt($used,'MiB').' / '.fmt($ram,'MiB')],
    ['RAM disponível',fmt($mem['MemAvailable'] ?? null,'MiB')],
    ['Swap',fmt($swapUsed,'MiB').' / '.fmt($swap,'MiB')],
    ['Disco raiz disponível',$free === false || $disk === false ? 'Indisponível' : fmt($free/1073741824,'GiB').' / '.fmt($disk/1073741824,'GiB')],
    ['Load average (1 min)',$load === false ? 'Indisponível' : number_format($load[0],2,',','.')],
    ['Uptime',fmt($days,'dias')],
    ['Agente local',agentOnline() ? 'Ping OK' : 'Indisponível'],
    ['PDO SQLite',extension_loaded('pdo_sqlite') ? 'Disponível' : 'Indisponível'],
    ['PHP',PHP_VERSION],
];
header('Content-Type: text/html; charset=UTF-8');
?><!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30"><title>VPS Control Lite</title>
<style>
:root{color-scheme:light dark;--bg:#f3f6fa;--fg:#17283b;--card:#fff;--border:#dce4ed;--muted:#50677e}
@media(prefers-color-scheme:dark){:root{--bg:#0d1725;--fg:#e9f0f8;--card:#172538;--border:#304358;--muted:#9eb4ca}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px system-ui,sans-serif}
header{background:#12304f;color:#fff;padding:24px}header h1{margin:0 0 6px;font-size:1.55rem}main{max-width:1050px;margin:auto;padding:24px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:14px}.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:18px}.label{font-size:.88rem;color:var(--muted);margin-bottom:12px}.value{font-size:1.25rem;font-weight:650;overflow-wrap:anywhere}
small,p{color:var(--muted)}footer{margin-top:20px;font-size:.85rem}
</style></head><body><header><h1>VPS Control Lite</h1>QA · <?=esc($version ?: 'preview')?> · Build <?=esc($build ?: '—')?></header>
<main><h2>Visão geral do servidor</h2><p>Monitoramento somente leitura · Atualização a cada 30 segundos.</p>
<div class="grid"><?php foreach ($cards as [$label,$value]): ?><section class="card"><div class="label"><?=esc($label)?></div><div class="value"><?=esc($value)?></div></section><?php endforeach; ?></div>
<footer>Coleta local: <?=esc(gmdate('Y-m-d H:i:s'))?> UTC. Não há operações administrativas nesta build.</footer></main></body></html>
