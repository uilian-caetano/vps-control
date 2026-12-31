<?php require_once __DIR__.'/../app/DisplayTime.php'; ?>
<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<?php $sectionTitle=['admin'=>'Visão geral','components'=>'Componentes','backups'=>'Backups','security'=>'Segurança','settings'=>'Configurações'][$section]; ?>
<title><?= html($sectionTitle) ?> · CDNS VPS Control</title>
<style nonce="<?= $nonce ?>">
*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#142841;font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header{background:#08172c;color:white}main,header>div{width:min(1110px,93%);margin:auto}
.row,nav{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
header>div{padding:16px 0}header b{font-size:19px;letter-spacing:-.6px}header b span{color:#71c5ff}
header button{color:white;background:transparent;border-color:#526881}
.section-nav{background:transparent;padding:0;justify-content:flex-start;gap:6px}.section-nav a{color:white;padding:8px 13px}.section-nav a:hover,.section-nav a[aria-current]{background:#28618b}
h1{font-size:clamp(25px,4vw,34px);letter-spacing:-1.2px;margin:0}h2{margin:0;font-size:16px}
main{padding:32px 0}nav{gap:3px;background:#e2e9f1;border-radius:10px;padding:4px}
a,button,input{padding:8px 15px;border-radius:7px;font:inherit;color:inherit}
a{text-decoration:none;font-weight:600}a[aria-current],button:hover{background:#125eae;color:white}
button,input{background:white;border:1px solid #cbd6e2}button,summary{cursor:pointer}input{max-width:100%}
.meta,small,.unit,.axis{color:#536880;font-size:13px}.meta{margin:15px 0}.live{color:#007263}.warn,#error{color:#a4430c}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px;margin-bottom:18px}
article,details{background:white;border:1px solid #dfe6ee;border-radius:15px;padding:21px;box-shadow:0 3px 8px #16345105}
strong{font-size:32px;letter-spacing:-1px}svg{display:block;width:100%;color:#006eaa;margin:10px 0}
article:nth-child(2) svg{color:#008473}article:nth-child(3) svg{color:#7956c5}article:nth-child(4) svg{color:#c66022}
circle:hover{r:5}summary{font-weight:650}details form{margin-top:14px}.account{overflow-wrap:anywhere}
@media(prefers-color-scheme:dark){body{background:#101b29;color:#e1eaf3}article,details{background:#192b3e;border-color:#33495e}nav{background:#25384d}button,input,select{background:#112133;color:#e1eaf3;border-color:#526881}.meta,small,.unit,.axis{color:#aabed0}.live{color:#62dbc4}.warn,#error{color:#ffc58c}svg{color:#67b9f2}article:nth-child(2) svg{color:#62dbc4}article:nth-child(3) svg{color:#bca6ff}article:nth-child(4) svg{color:#ffb57e}}
@media(min-width:1050px){header{position:fixed;inset:0 auto 0 0;width:216px;overflow-y:auto;overscroll-behavior:contain}header>div{width:100%;padding:22px 16px;flex-direction:column;align-items:stretch}.section-nav{flex-direction:column;align-items:stretch}.account{justify-content:flex-start;margin-top:18px}main{margin-left:236px;width:calc(100% - 260px);max-width:1250px}}.tools{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:12px 0 22px}.tools a{border:1px solid #8498ad66;padding:14px;text-align:center;border-radius:10px}.tools a:hover{background:#125eae;color:white}@media(max-width:720px){.grid{grid-template-columns:1fr}article{padding:16px}main{padding-top:20px}.account{font-size:13px}}
main a:not([aria-current]){color:#125eae}main a:visited:not([aria-current]){color:#5b3d88}main a:focus-visible{outline:2px solid #0879cc;outline-offset:3px}main .tools a:hover{color:#fff}
@media(prefers-color-scheme:dark){main a:not([aria-current]){color:#9bd7ff}main a:visited:not([aria-current]){color:#d2c1ff}main a:focus-visible{outline-color:#71c5ff}main .tools a:hover{color:#fff}}
.panel-brand{display:flex;align-items:center;gap:8px;color:white;font-weight:750;letter-spacing:-.4px}.panel-brand img{object-fit:contain;max-width:96px;height:auto;flex-shrink:0;border-radius:8px}.section-nav a[aria-current]{background:#125eae;box-shadow:inset 3px 0 0 #71c5ff}.section-nav a:focus-visible{outline:2px solid #71c5ff;outline-offset:2px}
@media(max-width:1049px){.section-nav{flex-wrap:nowrap;overflow-x:auto;width:100%;max-width:100%;padding:2px 0 8px;scrollbar-width:thin}.section-nav a{white-space:nowrap;flex:none}.panel-brand{max-width:100%}}
</style></head><body>
<header><div class="row"><?= panelBrand() ?><?= panelNavigation($section) ?><div class="row account"><?= $name ?>
<form method="post" action="/logout"><input type="hidden" name="csrf" value="<?= $token ?>"><button>Sair</button></form>
</div></div></header>
<main><div class="row"><h1><?= html($sectionTitle) ?></h1><?php if($section==='admin'): ?><nav aria-label="Período">
<?php foreach (['1h'=>'1 hora','24h'=>'24 horas','7d'=>'7 dias'] as $key=>$label): ?>
<a href="/admin?range=<?= $key ?>"<?= $range === $key ? ' aria-current="page"' : '' ?>><?= $label ?></a>
<?php endforeach ?>
</nav><?php endif ?></div>
<?php if($section==='admin'): ?><section aria-label="Ferramentas de hospedagem"><h2>Gerenciar hospedagem</h2><div class="tools"><a href="/sites?tab=domains">Domínios e subdomínios</a><a href="/sites?tab=files">Arquivos e SQLite</a><a href="/sites">PHP, HTML e aplicações</a><a href="/admin?section=components">Componentes</a><a href="/admin?section=security#firewall">Firewall</a><a href="/admin?section=security">Segurança</a><a href="/sites?tab=updates">Atualizações</a></div></section><div id="error" role="status"></div>
<div id="metrics"><?php dashboardContent($range); ?></div><?php endif ?>
<?php if($section==='components'): ?>
<details id="componentes" open><summary>Componentes · Instalar recursos</summary>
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
<details<?= isset($_GET['simular'])?' open':'' ?>><summary>Simulação de capacidade (avançado)</summary>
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
<?= in_array($component,['mariadb','redis'],true)?' · Socket Unix privado':($item['porta'] ? ' · Porta '.$item['porta'] : '') ?>
<?= $item['dependencias'] ? ' · Requer '.implode(', ',$item['dependencias']) : '' ?></p>
<?php endforeach ?>
<button>Simular seleção</button>
<?php if (!$invalid && isset($_GET['simular'])): ?>
<p role="status">RAM adicional <?= $capacity['ramEstimada'] ?> MiB · Disco adicional <?= $capacity['discoEstimado'] ?> MiB · Margem de RAM <?= $capacity['margemRam'] ?> MiB</p>
<?php endif ?>
</form></details>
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
<h2>Instalar recursos</h2>
<p>Escolha o recurso. O painel verifica os requisitos e mostra somente a próxima etapa. Nenhuma porta externa é aberta automaticamente.</p>
<?php
require_once __DIR__.'/../app/DisplayTime.php';
$overview=\VpsControl\ComponentJobs::overview();
$controls=\VpsControl\ComponentJobs::preparationControls($overview,$states);$canPrepare=$controls['prepare'];
$reviewFailures=['stale-plan'=>'O diagnóstico mudou (por exemplo, após atualizar o painel). Verifique novamente antes de confirmar.',
    'queue'=>'Outra operação está na fila. Aguarde antes de confirmar.','window'=>'A atualização QA está próxima. Aguarde a conclusão.',
    'qa-state'=>'A atualização QA está em curso, desativada ou seu estado não foi comprovado.',
    'unknown'=>'A liberação não pôde ser comprovada. O histórico foi preservado; não repita sem novo diagnóstico.'];
$summaryLabels=['running'=>'Em manutenção','plan'=>'Plano pronto para revisar','prepared'=>'Pacotes preparados',
    'sftp-ready'=>'Homologado','python-ready'=>'Homologado','refused'=>'Recusado','review'=>'Revisão necessária'];
$summaryActions=['plan'=>'Verificação do plano','apply'=>'Preparação dos pacotes','sftp-smoke'=>'Homologação SFTP','python-smoke'=>'Homologação Python'];
$summaryReasons=['request'=>'Pedido inválido','queue'=>'Outra operação está na fila','window'=>'A atualização automática está próxima; aguarde',
    'capacity'=>'Memória ou disco insuficiente','packages'=>'Pacotes ausentes, parciais ou já instalados','plan'=>'Plano APT não comprovado',
    'stale-plan'=>'O plano mudou; simule novamente','prior-review'=>'Uma operação anterior exige revisão','release'=>'Versões ativa/rollback incompatíveis',
    'ssh'=>'SSH administrativo não comprovado','services'=>'Saúde dos serviços não comprovada','pam'=>'PAM dedicado não comprovado',
    'schema'=>'Inventário Python ainda não preparado','sftp-preflight'=>'Pré-requisito SFTP ou conta ativa','python-preflight'=>'Pré-requisito Python não comprovado',
    'apply'=>'Instalação dos pacotes não comprovada','sftp-smoke'=>'Ensaio SFTP interrompido','python-smoke'=>'Ensaio Python interrompido',
    'apt-command'=>'O APT não conseguiu produzir a simulação local. Nenhum pacote instalado.',
    'apt-origin'=>'A simulação apresentou origem fora dos repositórios Debian 13 permitidos.',
    'apt-runtime'=>'A revisão do runtime Python ou a versão de venv não está no conjunto permitido.',
    'apt-scope'=>'O APT propôs dependência, alteração ou remoção fora do escopo permitido.',
    'apt-format'=>'A lista de dependências ou versões não pôde ser validada.',
    'apt-recheck'=>'A simulação de versões fixadas divergiu da primeira consulta.',
    'retention'=>'Histórico de operações exige revisão','unknown'=>'Operação não comprovada'];
?>
<section aria-label="Estado dos componentes de hospedagem">
<p><b>SFTP por senha:</b> <?= html($states['sftp-password']??'Indeterminado') ?> · <?= ($overview['sftp_ready']??false)?'Homologado (local)':'Ainda não homologado' ?></p>
<p><b>Python:</b> <?= html($states['python']??'Indeterminado') ?> · <?= ($overview['python_ready']??false)?'Homologado':'Ainda não homologado' ?></p>
<?php if(($overview['available']??false)===true): ?>
<?php if($overview['blocked']): ?><p class="warn" role="alert">Uma manutenção anterior exige revisão. Siga somente os dois passos de Revisão administrativa abaixo; instalação e homologação estão bloqueadas.</p><?php endif ?>
<?php if(is_array($overview['review_last']??null)): $lastReview=$overview['review_last']; ?>
<p role="status"><b>Última liberação da fila:</b> <?= $lastReview['status']==='review-cleared'?'Concluída.':html($reviewFailures[$lastReview['reason']]??'Não comprovada.') ?> <small><?= html(\VpsControl\DisplayTime::format('d/m H:i',$lastReview['checked_at'])) ?> (Brasília)</small></p>
<?php endif ?>
<?php if($overview['pending_age']!==null): ?><p role="status">Pedido na fila há <?= (int)$overview['pending_age'] ?> s. <?= $overview['pending_age']>=120?'A fila está demorando; não envie novamente.':'Aguarde a conclusão.' ?></p><?php endif ?>
<?php foreach($overview['last'] as $component=>$row): ?>
<p><b><?= $component==='python'?'Python':'SFTP por senha' ?></b> · <?= html($summaryActions[$row['action']]) ?>: <?= html($summaryLabels[$row['status']]) ?>
<?php if($row['reason']!==null): ?> · <?= html($summaryReasons[$row['reason']]??'Revisão necessária') ?><?php endif ?>
<br><small><?= html(\VpsControl\DisplayTime::format('d/m H:i',$row['checked_at'])) ?> (Brasília)</small>
<?php if(in_array($row['status'],['plan','running'],true)): ?>
<a href="/admin?maintenance_job=<?= html($row['job']) ?>&amp;proof=<?= html(\VpsControl\ComponentJobs::proof($row['job'],$session)) ?>#maintenance-result"><?= $row['status']==='plan'?'Reabrir plano':'Acompanhar pedido' ?></a>
<?php endif ?></p>
<?php endforeach ?>
<?php else: ?><p class="muted">Consulta de histórico indisponível nesta versão. Confira o resultado da operação atual abaixo.</p><?php endif ?>
</section>
<?php if (isset($_GET['maintenance_error'])): ?><p id="maintenance-error" class="warn" role="alert">Não foi possível iniciar. Confira a fila e o resultado abaixo antes de tentar novamente.</p><?php endif ?>
<?php if(($overview['blocked']??false)===true): ?>
<h4>Revisão administrativa</h4>
<p>Verifique a causa da falha anterior. O painel só libera a fila quando comprovar que nenhuma alteração ocorreu.</p>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="components.review-plan"><button>Verificar revisão administrativa</button></form>
<?php else: ?>
<details><summary>Diagnóstico administrativo (avançado)</summary>
<p>Verificação somente leitura do histórico, sem instalar ou reiniciar serviços.</p>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="components.review-plan"><button>Verificar revisão administrativa</button></form>
</details>
<?php endif ?>
<div class="grid">
<?php foreach(['sftp-password'=>['SFTP por senha','Envio de arquivos com usuário e senha, isolados por site.','components.sftp-smoke','Homologar SFTP (local)','/sites?tab=sftp'],
               'python'=>['Python','Publicação de aplicações WSGI e ASGI.','components.python-smoke','Homologar Python (local)','/sites?tab=python']] as $resource=>$card):
    $next=\VpsControl\ComponentJobs::nextPreparationStep($resource,$overview,$states); ?>
<article><h3><?= html($card[0]) ?></h3><p><?= html($card[1]) ?></p>
<?php if($next==='ready'): ?><p class="live">Disponível</p><a href="<?= html($card[4]) ?>">Gerenciar</a>
<?php elseif($next==='review'): ?><p class="warn">Aguardando liberação da fila acima.</p>
<?php elseif($next==='busy'): ?><p role="status">Aguarde a operação em andamento.</p>
<?php elseif($next==='install'||$next==='resume-plan'): ?>
<?php if($next==='resume-plan'): $resumeJob=$overview['last'][$resource]['job']; ?><p>Plano disponível. Confira as versões antes de instalar.</p><a href="/admin?maintenance_job=<?= html($resumeJob) ?>&amp;proof=<?= html(\VpsControl\ComponentJobs::proof($resumeJob,$session)) ?>#maintenance-result">Revisar plano</a><?php endif ?>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="components.maintenance-plan"><input type="hidden" name="component" value="<?= html($resource) ?>"><button><?= $next==='install'?'Preparar instalação':'Atualizar plano' ?></button></form>
<?php elseif($next==='recover-sftp'): ?>
<p role="status">A homologação anterior passou, mas o acesso não está disponível agora. Antes de repetir o teste local, confira o estado e recupere uma primeira tentativa de senha interrompida, se houver.</p>
<a href="/sites?tab=sftp">Verificar acessos SFTP</a>
<?php elseif($next==='verify'): ?>
<p>Pacotes instalados. Falta testar o funcionamento e o isolamento com contas fictícias. O teste não abre portas externas.</p>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="<?= html($card[2]) ?>">
<p><label><input type="checkbox" name="snapshot" value="yes" required> Possuo snapshot de recuperação.</label></p>
<p><label><input type="checkbox" name="confirm" value="yes" required> Autorizo o teste local e a liberação se aprovado.</label></p>
<button><?= html($card[3]) ?></button></form>
<?php else: ?><p>Estado indisponível. Consulte o diagnóstico.</p><?php endif ?>
</article><?php endforeach ?>
</div>
<?php
$maintenanceJob=$_GET['maintenance_job']??null;$maintenanceProof=$_GET['proof']??null;
if ($maintenanceJob!==null):
    try {$maintenance=\VpsControl\ComponentJobs::maintenanceStatus($maintenanceJob,$maintenanceProof,$session);}
    catch (Throwable) {$maintenance=['status'=>'unknown'];}
    $maintenanceLabel=['queued'=>'Na fila','running'=>'Em manutenção','plan'=>'Plano pronto para revisar','prepared'=>'Pacotes preparados, sem ativação','sftp-ready'=>'SFTP por senha homologado e disponível em loopback','python-ready'=>'Runtime Python homologado; cadastro disponível conforme memória','review-plan'=>'Diagnóstico da revisão concluído','review-cleared'=>'Fila de componentes liberada; nenhum pacote alterado','review-refused'=>'Liberação não confirmada','refused'=>'Operação recusada: capacidade, dependências ou fila exigem revisão','review'=>'Revisão administrativa necessária; não repita a operação','unknown'=>'Indisponível'][$maintenance['status']];
?>
<section id="maintenance-result" aria-label="Resultado da manutenção"><h4>Resultado da manutenção</h4><p role="status" aria-live="polite" id="maintenance-state"<?= in_array($maintenance['status'],['queued','running'],true) ? ' data-poll="1" data-job="'.html($maintenanceJob).'" data-proof="'.html($maintenanceProof).'"' : '' ?>><?= html($maintenanceLabel) ?></p>
<?php if($maintenance['status']==='review-refused'): ?><p class="warn"><?= html($reviewFailures[$maintenance['reason']??'unknown']??$reviewFailures['unknown']) ?></p><?php elseif ($maintenance['status']==='plan'):
    $plan=$maintenance['plan'];
?>
<p><b><?= $plan['component']==='python'?'Python':'SFTP por senha' ?></b> · Build ativa <?= (int)$plan['active_build'] ?> · Rollback <?= (int)$plan['rollback_build'] ?></p>
<?php if ($plan['upgrades']): ?><h4>Atualizações coordenadas</h4><ul>
<?php foreach ($plan['upgrades'] as $pkg): ?><li><?= html($pkg['name']) ?>: <?= html($pkg['from']) ?> → <?= html($pkg['to']) ?></li><?php endforeach ?>
</ul><?php endif ?>
<h4>Novos pacotes</h4><ul>
<?php foreach ($plan['installations'] as $pkg): ?><li><?= html($pkg['name']) ?>: <?= html($pkg['to']) ?></li><?php endforeach ?>
</ul><p>O plano será revalidado antes de instalar. Se alguma versão ou estado mudar, a operação será recusada.</p>
<?php if($canPrepare): ?><form method="post" action="/admin">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="components.maintenance-apply">
<input type="hidden" name="plan_job" value="<?= html($maintenanceJob) ?>"><input type="hidden" name="plan_proof" value="<?= html($maintenanceProof) ?>"><input type="hidden" name="approval" value="<?= html($plan['approval']) ?>">
<p><label><input type="checkbox" name="snapshot" value="yes" required> Revisei as versões e possuo snapshot do provedor para recuperação.</label></p>

<button>Confirmar e preparar pacotes</button>
</form><?php endif; elseif($maintenance['status']==='review-plan'):
    $review=$maintenance['review'];
    $reviewReasons=['no-block'=>'Não há bloqueio global na fila de componentes.',
        'before-mutation'=>'Histórico e estado atual comprovam uma falha antes de alterar os recursos. A fila pode ser liberada sem instalar ou remover pacotes.',
        'job-history'=>'O histórico do pedido anterior contém evidência que exige análise administrativa.',
        'apt-review'=>'Há uma transação de pacotes incompleta.',
        'sftp-review'=>'O histórico ou os recursos SFTP exigem revisão.',
        'python-review'=>'Um ensaio Python anterior exige revisão.',
        'sftp-bootstrap'=>'A preparação PAM/ingresso não está completa.',
        'sftp-active'=>'Existem acessos SFTP ativos; não serão interrompidos.',
        'package-state'=>'O estado do gerenciador de pacotes exige revisão.',
        'policy'=>'Existe uma política de inicialização de serviços que exige revisão.',
        'services'=>'Não foi possível comprovar todos os serviços e limites.',
        'unknown'=>'A situação exige análise administrativa independente.'];
?><p><?= html($reviewReasons[$review['cause']]??$reviewReasons['unknown']) ?></p>
<?php if($review['safe']&&($overview['blocked']??false)&&($overview['pending_age']??null)===null): ?>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="components.review-apply">
<input type="hidden" name="plan_job" value="<?= html($maintenanceJob) ?>"><input type="hidden" name="plan_proof" value="<?= html($maintenanceProof) ?>"><input type="hidden" name="approval" value="<?= html($review['approval']) ?>">
<p><label><input type="checkbox" name="snapshot" value="yes" required> Possuo snapshot de recuperação e confirmo liberar somente a fila comprovada.</label></p>
<button>Confirmar liberação da fila</button></form>
<?php endif; endif; ?></section><?php endif ?>
<?php if($canPrepare): ?>
<details><summary>Outros componentes · preparação avançada</summary>
<form method="post" action="/admin">
<input type="hidden" name="csrf" value="<?= $token ?>">
<input type="hidden" name="operation" value="components.prepare">
<label>Outros componentes <select name="component"><option value="mariadb">MariaDB + PHP MySQL</option><option value="redis">Redis</option><option value="certbot">Certbot</option></select></label>
<p><label><input type="checkbox" name="confirm" value="yes" required> Confirmo a preparação e possuo snapshot de recuperação.</label></p>

<button>Preparar componente</button>
</form></details>
<?php endif ?>
</details>
<details id="mariadb"<?= isset($_GET['maria_job'])||isset($_GET['maria_error'])?' open':'' ?>><summary>MariaDB · Banco SQL opcional</summary>
<p>Serviço compartilhado isolado por socket Unix, reserva de 350 MiB. Requer no mínimo 1800 MiB de RAM total, margem disponível, pacotes preparados e fila administrativa liberada. Não abre a porta 3306.</p>
<?php
require_once __DIR__.'/../app/SiteDataJobs.php';
$maJob=$_GET['maria_job']??null;$maProof=$_GET['proof']??null;$maState=['status'=>'unknown'];
if($maJob!==null){try{$maState=\VpsControl\SiteDataJobs::mariaStatus($maJob,$maProof,$session);}catch(Throwable){}}
$maBusy=in_array($maState['status'],['queued','running'],true);$maPlan=$maState['plan']??null;
$maResult=$maState['result']??null;$maLite=$capacity['inventario']['ram']<1800;
$maMessages=['capacity'=>'Memória insuficiente. Use SQLite.','not-ready'=>'Prepare os pacotes e confira a homologação.','review'=>'Revisão necessária; não repita a operação.',
    'exists'=>'Recurso existente; requer conferência.','busy'=>'Outra operação em andamento.','blocked'=>'Conclua a revisão administrativa.',
    'window'=>'Aguarde a atualização QA.','stale'=>'Plano alterado; verifique novamente.','unavailable'=>'Diagnóstico ou plano indisponível.',
    'host-active'=>'Host MariaDB ativo e verificado localmente.','not-active'=>'Nenhum host MariaDB gerenciado ativo.'];
if(isset($_GET['maria_error'])): ?><p role="status"><?= 'Operação MariaDB recusada.' ?></p><?php endif ?>
<?php if($maBusy): ?><p role="status" id="maria-state" data-job="<?= html($maJob) ?>" data-proof="<?= html($maProof) ?>"><?= $maState['status']==='queued'?'Na fila':'Em execução' ?></p>
<?php elseif($maResult!==null&&isset($maMessages[$maResult])): ?><p role="status"><?= html($maMessages[$maResult]) ?></p>
<?php elseif($maState['status']==='review'): ?><p role="status">Revisão administrativa necessária; não repita a operação. Dados preservados.</p>
<?php elseif($maJob!==null&&$maPlan===null): ?><p role="status">Resultado indisponível.</p><?php endif ?>
<?php if($maLite): ?><p class="warn">Perfil Lite incompatível com MariaDB. SQLite permanece disponível e recomendado.</p>
<?php elseif(!$maBusy): ?>
<?php if(is_array($maPlan)&&$maPlan['scope']==='host'): $maOverview=\VpsControl\ComponentJobs::overview();$maCanApply=($maOverview['available']??false)===true&&!$maOverview['blocked']&&$maOverview['pending_age']===null; ?>
<p>Plano: ativar somente o serviço MariaDB dedicado, mantendo serviço do fornecedor mascarado; reserva <?= $maPlan['memory_mib'] ?> MiB.</p>
<?php if($maCanApply): ?><form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="mariadb.host-apply">
<input type="hidden" name="plan_job" value="<?= html($maJob) ?>"><input type="hidden" name="plan_proof" value="<?= html($maProof) ?>"><input type="hidden" name="approval" value="<?= html($maPlan['approval']) ?>">
<p><label><input type="checkbox" required name="snapshot" value="yes"> Possuo snapshot de recuperação do servidor.</label></p>
<p><label><input type="checkbox" required name="confirm" value="yes"> Confirmo ativar o serviço MariaDB dedicado recém-preparado, sem abrir acesso TCP.</label></p>
<button>Ativar MariaDB</button></form>
<?php else: ?><p>Conclua a revisão administrativa antes de confirmar.</p><?php endif ?><?php endif ?>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="mariadb.host-status"><button>Verificar host (somente leitura)</button></form>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="mariadb.host-plan"><button>Verificar plano de ativação</button></form>
<p><a href="/sites?tab=sqlite#maria-tenant">Bancos MariaDB por site</a></p><?php endif ?>
</details>
<?php endif ?>
<?php if($section==='backups'): ?><details id="backups" open><summary>Backups do painel</summary><p><a href="/sites?tab=backups">Backups dos sites e bancos SQLite</a></p>
<p>O serviço diário cria uma cópia criptografada do banco do painel, restaura uma cópia separada para conferir integridade e conserva até sete arquivos. Este diagnóstico não lê o conteúdo dos backups, nem restaura ou altera dados; backup de sites e destino externo são etapas separadas.</p>
<?php
require_once __DIR__.'/../app/SiteDataJobs.php';
$bkJob=$_GET['backup_job']??null;$bkProof=$_GET['proof']??null;$bkStatus=['status'=>'unknown'];
if($bkJob!==null){try{$bkStatus=\VpsControl\SiteDataJobs::backupStatus($bkJob,$bkProof,$session);}catch(Throwable){}}
$bkPending=in_array($bkStatus['status'],['queued','running'],true);$bk=$bkStatus['backup']??null;
$bkLabels=['recent'=>'Serviço concluiu e a cópia recente correspondente está presente.','stale'=>'A última cópia correspondente tem mais de 30 horas.',
    'running'=>'Serviço diário em execução.','review'=>'O serviço ou inventário exige revisão.','unknown'=>'Não foi possível correlacionar uma execução bem-sucedida.',
    'not-installed'=>'Serviço ou timer não instalado.','service-query'=>'Não foi possível consultar o serviço de backups.','timer-query'=>'Não foi possível consultar o timer de backups.','archive-inventory'=>'Não foi possível consultar os metadados do inventário privado de backups.',
    'archive-directory'=>'Diretório de backup não corresponde ao proprietário ou modo privado esperado.',
    'archive-intermediate'=>'Encontrado arquivo intermediário de backup; revisão necessária.',
    'archive-unknown-entry'=>'Encontrada entrada não reconhecida no diretório de backups; inventário exige revisão.',
    'archive-unknown-entry-recent'=>'O serviço concluiu e uma cópia diária correspondente recente está presente. Há entrada não reconhecida; inventário ainda exige revisão.',
    'archive-unknown-entry-stale'=>'A última cópia diária correspondente tem mais de 30 horas. Há entrada não reconhecida; inventário ainda exige revisão.',
    'archive-metadata'=>'Metadados de uma cópia não correspondem às regras de segurança.',
    'archive-time'=>'Data de criação ou modificação de uma cópia não corresponde ao registro.',
    'archive-retention'=>'Quantidade de entradas excede a retenção prevista.'];
?>
<?php if(isset($_GET['backup_error'])): ?><p class="warn" role="alert">Diagnóstico indisponível.</p><?php endif ?>
<?php if($bkPending): ?><p id="backup-state" role="status" data-job="<?= html($bkJob) ?>" data-proof="<?= html($bkProof) ?>">Consultando...</p>
<?php elseif(is_array($bk)): $partial=str_starts_with($bk['status'],'archive-unknown-entry'); ?><p role="status"><?= html($bkLabels[$bk['status']]) ?></p><p>Timer diário: <?= $bk['timer_ready']?'Ativo e habilitado':'Não comprovado' ?> · <?= $partial?'Cópias diárias reconhecidas':'Cópias' ?>: <?= (!$partial&&str_starts_with($bk['status'],'archive-')||in_array($bk['status'],['service-query','timer-query','running'],true))?'Não verificada':$bk['count'] ?></p>
<?php if($bk['latest_at']!==null): ?><p><?= $partial?'Última cópia diária reconhecida':'Última cópia' ?>: <?= html(\VpsControl\DisplayTime::format('d/m/Y H:i',$bk['latest_at'])) ?> (Brasília) · <?= html(number_format($bk['latest_bytes']/1048576,2,',','.')) ?> MiB</p><?php endif ?>
<?php if($bk['last_service_at']!==null): ?><p>Última conclusão do serviço: <?= html(\VpsControl\DisplayTime::format('d/m/Y H:i',$bk['last_service_at'])) ?> (Brasília).</p><?php endif ?>
<?php elseif($bkJob!==null): ?><p role="status">Diagnóstico inconclusivo; nenhuma alteração foi realizada.</p><?php endif ?>
<?php if(!$bkPending): ?><form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.status"><button>Verificar backups (somente leitura)</button></form><?php endif ?>
</details><?php endif ?>
<?php if($section==='components'): ?><details id="redis-qa"<?= isset($_GET['redis_job'])||isset($_GET['redis_error'])?' open':'' ?>><summary>Redis · Homologação local</summary>
<p>Cache opcional em memória por site, sem persistência ou porta TCP. SQLite continua sendo a opção padrão. Cada cache reservará 64 MiB; o servidor verifica capacidade e isolamento antes de permitir ativação.</p>
<?php
require_once __DIR__.'/../app/SiteDataJobs.php';
$rdJob=$_GET['redis_job']??null;$rdProof=$_GET['proof']??null;$rdStatus=['status'=>'unknown'];
if($rdJob!==null){try {$rdStatus=\VpsControl\SiteDataJobs::redisStatus($rdJob,$rdProof,$session);} catch(Throwable) {}}
$rdPending=in_array($rdStatus['status'],['queued','running'],true);$rdResult=$rdStatus['result']??null;
$rdLabels=['ready'=>'Redis homologado localmente. A ativação por site será uma operação separada.',
    'not-ready'=>'Redis ainda não homologado. Prepare os pacotes e execute o ensaio.',
    'window'=>'A atualização automática está próxima; aguarde.',
    'busy'=>'Outra operação está na fila; aguarde.',
    'blocked'=>'Libere primeiro a revisão de componentes.',
    'capacity'=>'Capacidade insuficiente para este ensaio; mantenha SQLite.'];
?>
<?php if(isset($_GET['redis_error'])): ?><p role="alert" class="warn"><?= 'Pedido recusado ou indisponível.' ?></p><?php endif ?>
<?php if($rdPending): ?><p id="redis-state" role="status" data-job="<?= html($rdJob) ?>" data-proof="<?= html($rdProof) ?>"><?= $rdStatus['status']==='queued'?'Na fila':'Em execução' ?></p>
<?php elseif(isset($rdLabels[$rdResult??''])): ?><p role="status"><?= html($rdLabels[$rdResult]) ?></p>
<?php elseif($rdStatus['status']==='review'): ?><p class="warn" role="status">Revisão necessária. Não repita o ensaio; o histórico foi preservado.</p>
<?php elseif($rdJob!==null): ?><p role="status">Resultado indisponível.</p><?php endif ?>
<?php if(!$rdPending): ?>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="redis.status"><button>Verificar homologação (somente leitura)</button></form>
<?php if(($overview['available']??false)===true&&!$overview['blocked']&&$overview['pending_age']===null&&in_array($states['redis']??'',['Pacote instalado','Bloqueado pelo systemd'],true)&&$rdResult!=='ready'&&$rdStatus['status']!=='review'): ?>
<form method="post" action="/admin"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="redis.smoke">
<p><label><input type="checkbox" name="snapshot" value="yes" required> Possuo snapshot de recuperação.</label></p>
<p><label><input type="checkbox" name="confirm" value="yes" required> Autorizo o ensaio local em duas contas fictícias, sem alterar os sites nem abrir portas.</label></p>
<button>Homologar Redis localmente</button></form>
<?php else: ?><p>Conclua a revisão administrativa e prepare Redis em Componentes, se a capacidade permitir.</p><?php endif ?>
<?php endif ?></details><?php endif ?>
<?php if($section==='settings'): require_once __DIR__.'/../app/ComponentJobs.php';$overview=\VpsControl\ComponentJobs::overview(); ?><details id="timezone" open><summary>Sistema · Fuso horário do servidor</summary>
<p>O horário apresentado no painel já usa Brasília. Verifique o fuso do próprio servidor para ajustar os serviços e agendamentos locais, sem alterar o relógio real.</p>
<?php
require_once __DIR__.'/../app/SiteDataJobs.php';
$tzJob=$_GET['timezone_job']??null;$tzProof=$_GET['proof']??null;$tzStatus=['status'=>'unknown'];
if ($tzJob!==null) {
    try {$tzStatus=\VpsControl\SiteDataJobs::timezoneStatus($tzJob,$tzProof,$session);}
    catch(Throwable) {}
}
$tzPending=in_array($tzStatus['status'],['queued','running'],true);
$tzPlan=$tzStatus['plan']??null;$tzResult=$tzStatus['result']??null;
$tzLabels=['unavailable'=>'Não foi possível verificar o fuso. Nenhuma mudança aplicada.',
    'stale'=>'O plano mudou. Verifique o fuso novamente.',
    'window'=>'A atualização automática está próxima. Aguarde e verifique o plano novamente.',
    'busy'=>'Outra operação está na fila. Aguarde.',
    'blocked'=>'Libere primeiro a revisão administrativa de componentes.'];
?>
<?php if(isset($_GET['timezone_error'])): ?><p role="alert" class="warn"><?= 'Pedido recusado ou indisponível; verifique o estado da fila.' ?></p><?php endif ?>
<?php if($tzPending): ?>
<p id="timezone-state" role="status" data-job="<?= html($tzJob) ?>" data-proof="<?= html($tzProof) ?>"><?= $tzStatus['status']==='queued'?'Verificação na fila':'Operação em andamento' ?></p>
<?php elseif($tzResult==='applied'): ?><p class="live" role="status">Fuso America/Sao_Paulo aplicado e verificado. Relógio real e serviços preservados.</p>
<?php elseif(isset($tzLabels[$tzResult??''])): ?><p role="status"><?= html($tzLabels[$tzResult]) ?></p>
<?php elseif($tzStatus['status']==='review'): ?><p class="warn" role="status">Revisão necessária. O histórico foi preservado; não repita a alteração.</p>
<?php elseif($tzJob!==null&&$tzStatus['status']==='unknown'): ?><p role="status">Resultado indisponível. Faça uma nova verificação antes de alterar.</p>
<?php endif ?>
<?php if(is_array($tzPlan)): ?>
<p>Fuso atual: <b><?= html($tzPlan['current']) ?></b> · Desejado: <b>America/Sao_Paulo</b></p>
<?php if($tzPlan['ready']): ?><p class="live" role="status">Fuso já correto, não é necessário alterar.</p>
<?php elseif(($overview['available']??false)===true&&!$overview['blocked']&&$overview['pending_age']===null): ?>
<form method="post" action="/admin">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="timezone.apply">
<input type="hidden" name="plan_job" value="<?= html($tzJob) ?>"><input type="hidden" name="plan_proof" value="<?= html($tzProof) ?>">
<input type="hidden" name="approval" value="<?= html($tzPlan['approval']) ?>">
<p><label><input type="checkbox" name="snapshot" value="yes" required> Possuo snapshot de recuperação do servidor.</label></p>
<p><label><input type="checkbox" name="confirm" value="yes" required> Confirmo ajustar somente o fuso do servidor para America/Sao_Paulo.</label></p>
<button>Aplicar fuso de Brasília</button>
</form>
<?php else: ?><p>Conclua a revisão ou aguarde as operações de componentes antes de alterar o fuso.</p><?php endif ?>
<?php endif ?>
<?php if(!$tzPending): ?><form method="post" action="/admin">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="timezone.plan"><button>Verificar fuso (somente leitura)</button>
</form><?php endif ?>
</details><?php endif ?>
<?php if($section==='security'): ?><details id="firewall"<?= isset($_GET['firewall'])?' open':'' ?>><summary>Firewall · Proteção dos sites</summary>
<?php
require_once __DIR__.'/../app/SiteDataJobs.php';
$fw=\VpsControl\SiteDataJobs::firewallInfo();
$fwLabels=['not-configured'=>'Nenhuma tabela de bloqueio gerenciada pelo CDNS foi encontrada.',
    'review'=>'Tabela ou registro de gerenciamento encontrado; a propriedade exige revisão.',
    'stale'=>'Diagnóstico desatualizado; não é possível confirmar o estado atual.',
    'unavailable'=>'Diagnóstico do firewall indisponível.'];
?>
<p role="status" class="<?= $fw['status']==='not-configured'?'meta':'warn' ?>"><?= html($fwLabels[$fw['status']]) ?></p>
<p>Esta leitura verifica somente a futura tabela de bloqueio de IPs diretos dos sites nas portas 80 e 443. Endereços de visitantes atrás do proxy Cloudflare precisam de proteção na própria Cloudflare; bloquear um IP do proxy pode interromper vários visitantes. Não informa nem altera as regras do provedor, de terceiros, SSH ou acesso administrativo na porta 8443.</p>
<?php if($fw['checked_at']!==null): ?><p class="meta">Última consulta: <?= html(date('d/m/Y H:i:s',$fw['checked_at'])) ?></p><?php endif ?>
<p>Bloquear ou desbloquear IPs ainda depende da homologação do executor dedicado e da confirmação administrativa.</p>
<p><a href="/admin?firewall=1#firewall">Atualizar visualização</a></p>
</details>
<details id="seguranca" open><summary>Segurança da conta</summary>
<form method="post" action="/sessions/revoke-others"><input type="hidden" name="csrf" value="<?= $token ?>"><button>Encerrar outras sessões</button></form>
<form method="post" action="/recovery/codes"><input type="hidden" name="csrf" value="<?= $token ?>">

<label><input type="checkbox" name="confirm" value="yes" required> Confirmo substituir todos os códigos anteriores de recuperação.</label><button>Substituir códigos de recuperação</button></form>
</details><?php endif ?><?php if($section==='settings'): ?><details id="atualizacoes"><summary>Sistema · Atualizações</summary><p><?= html(panelReleaseLabel()) ?> · Canal experimental.</p><p>Atualização QA por revisão GitHub, com testes aprovados, checksum e restauração. A configuração e autorização da atualização ficam na página própria.</p><p><a href="/sites?tab=updates">Abrir atualizações</a></p></details><?php endif ?><footer class="meta">VPS Control · <?= html(panelReleaseLabel()) ?> · Entrega experimental</footer></main>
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
if(document.getElementById('metrics'))setTimeout(refresh,60000);
async function maintenancePoll(){
    const node=document.getElementById('maintenance-state');
    if(!node || node.dataset.poll!=='1')return;
    try {
        const url='/admin?maintenance_status='+encodeURIComponent(node.dataset.job)+'&proof='+encodeURIComponent(node.dataset.proof);
        const response=await fetch(url,{redirect:'manual',cache:'no-store'});
        if(response.type==='opaqueredirect'){location.replace('/login');return;}
        if(!response.ok)throw Error();
        const value=await response.json();
        if(value.status==='queued'||value.status==='running'){
            node.textContent=value.status==='queued'?'Na fila':'Em manutenção';
        }else if(['plan','prepared','sftp-ready','python-ready','review-plan','review-cleared','review-refused','refused','review'].includes(value.status)){location.reload();return;}
    }catch{node.textContent='Não foi possível consultar o status; tentando novamente.';}
    setTimeout(maintenancePoll,3000);
}
setTimeout(maintenancePoll,3000);
async function timezonePoll(){
    const node=document.getElementById('timezone-state');if(!node)return;
    try {
        const url='/admin?timezone_status='+encodeURIComponent(node.dataset.job)+'&proof='+encodeURIComponent(node.dataset.proof);
        const response=await fetch(url,{redirect:'manual',cache:'no-store'});
        if(response.type==='opaqueredirect'){location.replace('/login');return;}
        if(!response.ok)throw Error();
        const value=await response.json();
        if(['done','failed','review','unknown'].includes(value.status)){location.reload();return;}
        node.textContent=value.status==='queued'?'Na fila':'Operação em andamento';
    } catch {node.textContent='Não foi possível consultar; tentando novamente.';}
    setTimeout(timezonePoll,3000);
}
setTimeout(timezonePoll,3000);
async function redisPoll(){
    const node=document.getElementById('redis-state');if(!node)return;
    try {
        const url='/admin?redis_status='+encodeURIComponent(node.dataset.job)+'&proof='+encodeURIComponent(node.dataset.proof);
        const response=await fetch(url,{redirect:'manual',cache:'no-store'});
        if(response.type==='opaqueredirect'){location.replace('/login');return;}
        if(!response.ok)throw Error();
        const value=await response.json();
        if(['done','failed','review','unknown'].includes(value.status)){location.reload();return;}
        node.textContent=value.status==='queued'?'Na fila':'Em execução';
    }catch{node.textContent='Não foi possível consultar; tentando novamente.';}
    setTimeout(redisPoll,3000);
}
setTimeout(redisPoll,3000);
async function backupPoll(){
    const node=document.getElementById('backup-state');if(!node)return;
    try {const url='/admin?backup_status='+encodeURIComponent(node.dataset.job)+'&proof='+encodeURIComponent(node.dataset.proof);
        const response=await fetch(url,{redirect:'manual',cache:'no-store'});
        if(response.type==='opaqueredirect'){location.replace('/login');return;}
        if(!response.ok)throw Error();const value=await response.json();
        if(['done','review','unknown'].includes(value.status)){location.reload();return;}
    }catch{node.textContent='Diagnóstico temporariamente indisponível.';}
    setTimeout(backupPoll,3000);
}
setTimeout(backupPoll,3000);
async function mariaPoll(){
    const node=document.getElementById('maria-state');if(!node)return;
    try {
        const url='/admin?maria_status='+encodeURIComponent(node.dataset.job)+'&proof='+encodeURIComponent(node.dataset.proof);
        const response=await fetch(url,{redirect:'manual',cache:'no-store'});
        if(response.type==='opaqueredirect'){location.replace('/login');return;}
        if(!response.ok)throw Error();const value=await response.json();
        if(['done','failed','review','unknown'].includes(value.status)){location.reload();return;}
        node.textContent=value.status==='queued'?'Na fila':'Em execução';
    }catch{node.textContent='Diagnóstico temporariamente indisponível.';}
    setTimeout(mariaPoll,3000);
}
setTimeout(mariaPoll,3000);
function openSection(){
    const hash=location.hash.slice(1),section=document.getElementById(hash);
    if(section instanceof HTMLDetailsElement){section.open=true;section.scrollIntoView();return;}
    const legacy={componentes:'components','redis-qa':'components','mariadb':'components','maintenance-result':'components','maintenance-error':'components',backups:'backups',seguranca:'security',firewall:'security',timezone:'settings',atualizacoes:'settings'};
    if(Object.hasOwn(legacy,hash)&&!section){location.replace('/admin?section='+legacy[hash]+'#'+hash);}
}
window.addEventListener('hashchange',openSection);openSection();
</script></body></html>
