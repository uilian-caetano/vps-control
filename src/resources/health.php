<?php
declare(strict_types=1);

require_once __DIR__ . "/../app/DisplayTime.php";

require_once __DIR__ . '/../app/LocalHealth.php';

function healthContent(string $range): void
{
    try {
        $db = getenv('VPS_CONTROL_HEALTH', true) ?: '/var/lib/vps-control-health/health.sqlite3';
        $cards = \VpsControl\LocalHealth::read($db, $range, time());
    } catch (Throwable $error) {
        $cards = [];
    }
?>
<section class="grid" aria-label="Disponibilidade local">
<?php if (!$cards): ?>
<article><h2>Disponibilidade local</h2><p>Sem verificações recentes.</p></article>
<?php endif ?>
<?php foreach ($cards as $scheme => $card): ?>
<article>
<div class="row"><h2><?= $scheme ?> local</h2>
<b class="<?= $card['warning'] ? 'warn' : 'live' ?>"><?= html($card['state']) ?></b></div>
<p>Última verificação <?= \VpsControl\DisplayTime::format('d/m H:i:s', $card['last']) ?> (Brasília) · <?= $card['ms'] ?> ms</p>
<?php if ($card['event']): ?><p><?= html($card['event']) ?></p><?php endif ?>
<?php if ($card['certificate']): ?><p class="<?= $card['warning'] ? 'warn' : 'live' ?>">Certificado · <?= html($card['certificate']) ?></p><?php endif ?>
<small>Período selecionado · <?= $card['total'] ?> verificações · <?= $card['errors'] ?> falhas</small>
</article>
<?php endforeach ?>
</section>
<?php
}
