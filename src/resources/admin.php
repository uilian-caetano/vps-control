<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Visão geral · VPS Control</title>
<style nonce="<?= $nonce ?>">
*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#142841;font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header{background:#10243b;color:white}main,header>div{width:min(1110px,93%);margin:auto}
.row,nav{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
header>div{padding:16px 0}header b{font-size:19px;letter-spacing:-.6px}header b span{color:#63e2cd}
header button{color:white;background:transparent;border-color:#526881}
.section-nav{background:transparent;padding:0;justify-content:flex-start;gap:6px}.section-nav a{color:white;padding:8px 13px}.section-nav a:hover,.section-nav a[aria-current]{background:#28618b}
h1{font-size:clamp(25px,4vw,34px);letter-spacing:-1.2px;margin:0}h2{margin:0;font-size:16px}
main{padding:32px 0}nav{gap:3px;background:#e2e9f1;border-radius:10px;padding:4px}
a,button,input{padding:8px 15px;border-radius:7px;font:inherit;color:inherit}
a{text-decoration:none;font-weight:600}a[aria-current],button:hover{background:#174a78;color:white}
button,input{background:white;border:1px solid #cbd6e2}button,summary{cursor:pointer}input{max-width:100%}
.meta,small,.unit,.axis{color:#536880;font-size:13px}.meta{margin:15px 0}.live{color:#007263}.warn,#error{color:#a4430c}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px;margin-bottom:18px}
article,details{background:white;border:1px solid #dfe6ee;border-radius:15px;padding:21px;box-shadow:0 3px 8px #16345105}
strong{font-size:32px;letter-spacing:-1px}svg{display:block;width:100%;color:#006eaa;margin:10px 0}
article:nth-child(2) svg{color:#008473}article:nth-child(3) svg{color:#7956c5}article:nth-child(4) svg{color:#c66022}
circle:hover{r:5}summary{font-weight:650}details form{margin-top:14px}.account{overflow-wrap:anywhere}
@media(prefers-color-scheme:dark){body{background:#101b29;color:#e1eaf3}article,details{background:#192b3e;border-color:#33495e}nav{background:#25384d}button,input,select{background:#112133;color:#e1eaf3;border-color:#526881}.meta,small,.unit,.axis{color:#aabed0}.live{color:#62dbc4}.warn,#error{color:#ffc58c}svg{color:#67b9f2}article:nth-child(2) svg{color:#62dbc4}article:nth-child(3) svg{color:#bca6ff}article:nth-child(4) svg{color:#ffb57e}}
@media(min-width:1050px){header{position:fixed;inset:0 auto 0 0;width:216px}header>div{width:100%;padding:22px 16px;flex-direction:column;align-items:stretch}.section-nav{flex-direction:column;align-items:stretch}.account{justify-content:flex-start;margin-top:18px}main{margin-left:236px;width:calc(100% - 260px);max-width:1250px}}.tools{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:12px 0 22px}.tools a{border:1px solid #8498ad66;padding:14px;text-align:center;border-radius:10px}.tools a:hover{background:#174a78;color:white}@media(max-width:720px){.grid{grid-template-columns:1fr}article{padding:16px}main{padding-top:20px}.account{font-size:13px}}
main a:not([aria-current]){color:#174a78}main a:visited:not([aria-current]){color:#5b3d88}main a:focus-visible{outline:2px solid #008b83;outline-offset:3px}main .tools a:hover{color:#fff}
@media(prefers-color-scheme:dark){main a:not([aria-current]){color:#9bd7ff}main a:visited:not([aria-current]){color:#d2c1ff}main a:focus-visible{outline-color:#63e2cd}main .tools a:hover{color:#fff}}
</style></head><body>
<header><div class="row"><b><span>▰</span> VPS Control</b><?= panelNavigation('admin') ?><div class="row account"><?= $name ?>
<form method="post" action="/logout"><input type="hidden" name="csrf" value="<?= $token ?>"><button>Sair</button></form>
</div></div></header>
<main><div class="row"><h1>Visão geral</h1><nav aria-label="Período">
<?php foreach (['1h'=>'1 hora','24h'=>'24 horas','7d'=>'7 dias'] as $key=>$label): ?>
<a href="/admin?range=<?= $key ?>"<?= $range === $key ? ' aria-current="page"' : '' ?>><?= $label ?></a>
<?php endforeach ?>
</nav></div>
<section aria-label="Ferramentas de hospedagem"><h2>Gerenciar hospedagem</h2><div class="tools"><a href="/sites?tab=domains">Domínios e subdomínios</a><a href="/sites?tab=files">Arquivos e SQLite</a><a href="/sites">PHP, HTML e aplicações</a><a href="#componentes">Componentes</a><a href="#seguranca">Segurança</a><a href="#atualizacoes">Atualizações</a></div></section><div id="error" role="status"></div>
<div id="metrics"><?php dashboardContent($range); ?></div>
<details id="componentes"<?= (isset($_GET['simular']) || isset($_GET['component_job'])) ? ' open' : '' ?>><summary>Servidor · Recomendações</summary>
<?php
require_once __DIR__.'/../app/Capacity.php';
$choices = $_GET['modulos'] ?? [];
$invalid = !is_array($choices) || !array_is_list($choices) || count($choices)>6;
$inventory = \VpsControl\Capacity::inventory();
$states = \VpsControl\Capacity::componentStates();
try {
    $capacity = \VpsControl\Capacity::additions($inventory,$invalid ? [] : $choices);
} catch (InvalidArgumentException $error) {
    $invalid=true;
    $capacity = \VpsControl\Capacity::additions($inventory,[]);
}
?>
<p>Perfil sugerido <b><?= $capacity['perfil'] ?></b> · RAM disponível <?= $capacity['inventario']['livre'] ?> MiB · Reserva <?= $capacity['reservaMiB'] ?> MiB</p>
<p>Estimativas para novas instalações. A análise considera memória disponível, carga e pressão de memória. Reabra a página após alterar recursos.</p>
<?php foreach ($capacity['bloqueios'] as $reason): ?><p class="warn"><?= htmlspecialchars($reason) ?></p><?php endforeach ?>
<?php foreach ($capacity['recomendacoes'] as $tip): ?><p><?= htmlspecialchars($tip) ?></p><?php endforeach ?>
<h2>Central de Componentes</h2>
<form method="get" action="/admin#componentes">
<input type="hidden" name="range" value="<?= htmlspecialchars($range) ?>">
<input type="hidden" name="simular" value="1">
<p>Selecione módulos para estimar o consumo adicional. A simulação não altera serviços.</p>
<?php if ($invalid): ?><p role="alert">Seleção inválida. Revise os módulos.</p><?php endif ?>
<?php foreach ($capacity['componentes'] as $component=>$item): ?>
<p><label><?php if ($item['classe']!=='Essencial'): ?>
<input type="checkbox" name="modulos[]" value="<?= htmlspecialchars($component) ?>"<?= in_array($component,$capacity['selecao'],true)?' checked':'' ?>>
<?php endif ?><b><?= htmlspecialchars($component) ?></b></label> · <?= $states[$component] ?> · <?= $item['classe'] ?><br>
<?= $item['ram'] ?> MiB de RAM · <?= $item['disco'] ?> MiB de disco
<?= $item['porta'] ? ' · Porta '.$item['porta'] : '' ?>
<?= $item['dependencias'] ? ' · Requer '.implode(', ',$item['dependencias']) : '' ?></p>
<?php endforeach ?>
<button>Simular seleção</button>
<?php if (!$invalid && isset($_GET['simular'])): ?>
<p role="status">RAM adicional <?= $capacity['ramEstimada'] ?> MiB · Disco adicional <?= $capacity['discoEstimado'] ?> MiB · Margem de RAM <?= $capacity['margemRam'] ?> MiB</p>
<?php endif ?>
</form>
<?php
require_once __DIR__.'/../app/ComponentJobs.php';
$job=$_GET['component_job']??null;
if ($job!==null):
    try {
        $jobStatus=\VpsControl\ComponentJobs::status($job);
        $label=['queued'=>'Na fila','running'=>'Preparando','prepared'=>'Pacotes preparados (sem ativação)','refused'=>'Recusado','review'=>'Revisão administrativa necessária','unknown'=>'Indisponível'][$jobStatus];
    } catch (Throwable $error) { $label='Indisponível'; }
?>
<p role="status">Preparação de componente: <?= html($label) ?></p>
<?php if (is_string($job)): ?><p>Protocolo: <?= html($job) ?></p><?php endif ?>
<?php endif ?>
<h3>Preparar componente opcional</h3>
<p>Instala somente os pacotes autorizados. Não ativa aplicações ou serviços; novas unidades permanecem mascaradas. Configuração existente ou parcial requer revisão manual. Exige capacidade livre, confirmação e snapshot.</p>
<form method="post" action="/admin">
<input type="hidden" name="csrf" value="<?= $token ?>">
<input type="hidden" name="operation" value="components.prepare">
<label>Componente <select name="component"><option value="python">Python (venv)</option><option value="mariadb">MariaDB + PHP MySQL</option><option value="redis">Redis</option><option value="certbot">Certbot</option></select></label>
<p><label><input type="checkbox" name="confirm" value="yes" required> Confirmo a preparação e possuo snapshot de recuperação.</label></p>
<p><label>Código TOTP atual <input name="code" inputmode="numeric" required maxlength="6" pattern="[0-9]{6}" autocomplete="one-time-code"></label></p>
<button>Preparar componente</button>
</form>
</details>
<details id="seguranca"><summary>Segurança da conta</summary>
<form method="post" action="/sessions/revoke-others"><input type="hidden" name="csrf" value="<?= $token ?>"><button>Encerrar outras sessões</button></form>
<form method="post" action="/recovery/codes"><input type="hidden" name="csrf" value="<?= $token ?>">
<p><label>Código atual do autenticador <input name="code" inputmode="numeric" required maxlength="6" pattern="[0-9]{6}"></label></p>
<button>Substituir códigos de recuperação</button></form>
</details><details id="atualizacoes"><summary>Sistema · Atualizações</summary><p><?= html(panelReleaseLabel()) ?> · Canal experimental.</p><p>Atualização de código com preservação de dados disponível pelo instalador. Execução pelo navegador ainda indisponível: exige worker administrativo, chave de assinatura confiável e pacote assinado. Nenhum comando root será executado por este formulário.</p><p><a href="https://github.com/uilian-caetano/vps-control/actions" rel="noreferrer noopener">Consultar testes e pacotes</a></p></details><footer class="meta">VPS Control · <?= html(panelReleaseLabel()) ?> · Entrega experimental</footer></main>
<script nonce="<?= $nonce ?>">
async function refresh(){
    try {
        const response=await fetch('/admin?range=<?= $range ?>&refresh=1',{redirect:'manual',cache:'no-store'});
        if(response.type==='opaqueredirect'){ location.replace('/login'); return; }
        if(!response.ok || response.headers.get('X-Dashboard')!=='metrics') throw Error();
        document.getElementById('metrics').innerHTML=await response.text();
        document.getElementById('error').textContent='';
    } catch {
        document.getElementById('error').textContent='Falha na atualização. Os dados exibidos podem estar desatualizados.';
    }
    setTimeout(refresh,60000);
}
setTimeout(refresh,60000);
function openSection(){const section=document.getElementById(location.hash.slice(1));if(section instanceof HTMLDetailsElement){section.open=true;section.scrollIntoView();}}
window.addEventListener('hashchange',openSection);openSection();
</script></body></html>
