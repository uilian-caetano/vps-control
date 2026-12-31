<?php
declare(strict_types=1);

require_once __DIR__ . "/../app/DisplayTime.php";
use VpsControl\SiteInventory;

/** $database, $session, $tab, $message, $nonce, $navigation are authenticated route inputs. */
$token=html($session['csrf_token']);
$name=html($session['username']);
$sites=SiteInventory::list($database);
$pythonReady=in_array($tab,['sites','python'],true)&&\VpsControl\SiteDataJobs::pythonAvailable($database);
$tlsStatus=in_array($tab,['sites','python'],true)?\VpsControl\SiteDataJobs::tlsStatus($database,$sites):[];
$publicationStatus=$tab==='sites'?\VpsControl\SiteDataJobs::publicationStatus($database,$sites):[];
$tabs=['sites'=>'Sites','domains'=>'Domínios','files'=>'Arquivos','logs'=>'Logs','sftp'=>'SFTP','sqlite'=>'Bancos de dados','python'=>'Python','cloudflare'=>'Cloudflare','updates'=>'Atualizações','backups'=>'Backups'];
$states=['draft'=>'Rascunho','reserved'=>'Conta criada','active'=>'Publicado'];
$release=html(panelReleaseLabel());
$activeBuild=trim((string)@file_get_contents(dirname(__DIR__,2).'/BUILD'));
if(!preg_match('/\A[0-9]{6}\z/D',$activeBuild)) $activeBuild=null;
?>
<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hospedagem · CDNS VPS Control</title>
<style nonce="<?= $nonce ?>">
*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#142841;font:15px/1.5 system-ui,sans-serif}header{background:#08172c;color:white}header>div,main{width:min(1110px,93%);margin:auto}header>div{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:14px 0}header b{font-size:19px}header b span{color:#71c5ff}.account{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.section-nav{display:flex;gap:6px;flex-wrap:wrap}.section-nav a{color:white;text-decoration:none;padding:8px 13px;border-radius:7px;font-weight:600}.section-nav a:hover,.section-nav a[aria-current]{background:#28618b}main{padding:28px 0}h1{margin:0 0 8px;font-size:30px}h2{margin:0 0 10px;font-size:20px}p{margin:8px 0 14px}article{background:white;border:1px solid #dfe6ee;border-radius:14px;padding:22px;margin-bottom:16px}input,button,select,textarea{max-width:100%;font:inherit;padding:10px;border:1px solid #cbd6e2;border-radius:7px}input:not([type=checkbox]),select,textarea{display:block;width:min(100%,440px);margin-top:5px}button{cursor:pointer;background:#185483;color:white;border-color:#185483;font-weight:650}button:hover{background:#103b60}header button{background:transparent;color:white;border-color:#526881}label{display:block;margin:12px 0}table{width:100%;border-collapse:collapse}td,th{padding:10px;border-bottom:1px solid #dfe6ee;text-align:left}p[role=status]{padding:10px;background:#fff4df;border-radius:7px;color:#83440b}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f5f9;padding:10px}details{margin:14px 0;padding:12px;border:1px solid #dfe6ee;border-radius:9px}summary{font-weight:650;cursor:pointer}.tabs{display:flex;gap:5px;flex-wrap:wrap;border-bottom:1px solid #cbd6e2;margin:8px 0 20px;padding-bottom:6px}.tabs a{padding:9px 15px;border-radius:8px;color:#244662;text-decoration:none;font-weight:650}.tabs a[aria-current=page]{background:#125eae;color:white}.muted{color:#526b81}.table-wrap{overflow:auto}.badge{display:inline-block;padding:3px 9px;border-radius:12px;background:#e3eef8;color:#164a77;font-size:13px}.badge.active{background:#e0f4e8;color:#086139}.badge.reserved{background:#f8ecd0;color:#79500b}footer{color:#526b81;margin:15px 0;font-size:13px}
@media(min-width:1050px){header{position:fixed;inset:0 auto 0 0;width:216px;overflow-y:auto;overscroll-behavior:contain}header>div{width:100%;padding:22px 16px;align-items:stretch;flex-direction:column}.section-nav{flex-direction:column}.account{margin-top:18px}main{margin-left:236px;width:calc(100% - 260px);max-width:1100px}}
@media(prefers-color-scheme:dark){body{background:#101b29;color:#e1eaf3}article{background:#192b3e;border-color:#33495e}details,td,th,.tabs{border-color:#33495e}input,select,textarea,pre{background:#112133;color:#e1eaf3;border-color:#526881}.muted,footer,.tabs a{color:#afc2d5}.tabs a[aria-current=page]{color:white}.badge{background:#25415a;color:#b3ddff}.badge.active{background:#174834;color:#c1f4d7}.badge.reserved{background:#4d3c16;color:#ffe2a5}p[role=status]{background:#3e2f16;color:#ffd39c}}
@media(max-width:600px){table{font-size:13px;overflow-wrap:anywhere}article{padding:15px}.tabs a{padding:8px 10px}}
/* Keep ordinary and visited content links readable in either color scheme. */
main a:not([aria-current]){color:#125eae}main a:visited:not([aria-current]){color:#5b3d88}main a:hover{text-decoration:underline}main a:focus-visible{outline:2px solid #0879cc;outline-offset:3px}
@media(prefers-color-scheme:dark){main a:not([aria-current]){color:#9bd7ff}main a:visited:not([aria-current]){color:#d2c1ff}main a:focus-visible{outline-color:#71c5ff}.tabs a[aria-current=page]{color:#fff}}
.panel-brand{display:flex;align-items:center;gap:8px;color:white;font-weight:750;letter-spacing:-.4px}.panel-brand img{object-fit:contain;max-width:96px;height:auto;flex-shrink:0;border-radius:8px}.section-nav a[aria-current]{background:#125eae;box-shadow:inset 3px 0 0 #71c5ff}
@media(max-width:1049px){.section-nav{flex-wrap:nowrap;overflow-x:auto;width:100%;max-width:100%;padding:2px 0 8px;scrollbar-width:thin}.section-nav a{white-space:nowrap;flex:none}.panel-brand{max-width:100%}}
</style></head><body>
<header><div><?= panelBrand() ?><?= $navigation ?><div class="account"><?= $name ?><form method="post" action="/logout"><input type="hidden" name="csrf" value="<?= $token ?>"><button>Sair</button></form></div></div></header>
<main><h1>Hospedagem</h1><p class="muted">Gerencie sites e seus recursos em um só lugar.</p>
<nav class="tabs" aria-label="Abas de hospedagem"><?php foreach ($tabs as $key=>$label): ?><a href="/sites?tab=<?= $key ?>"<?= $tab===$key?' aria-current="page"':'' ?>><?= html($label) ?></a><?php endforeach ?></nav>
<?php if ($message!==null): ?><p role="status"><?= html($message) ?></p><?php endif ?>
<?php if ($tab==='sites'): $bases=SiteInventory::subdomainBases(\VpsControl\SiteDataJobs::cloudflareZones()); ?>
<article><h2>Adicionar site</h2><p class="muted">Escolha o endereço completo ou cadastre somente o nome de um subdomínio de zona autorizada. O nome interno será criado automaticamente.</p>
<h3>Domínio ou endereço completo</h3>
<form method="post" action="/sites?tab=sites"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="site.add">
<input type="hidden" name="site_type" value="domain">
<label>Endereço <input name="domain" required maxlength="253" placeholder="exemplo.com.br ou loja.exemplo.com.br"></label>
<?php if($pythonReady): ?><label>Tipo de aplicação <select name="runtime"><option value="php">PHP / HTML</option><option value="python-wsgi">Python WSGI</option><option value="python-asgi">Python ASGI</option></select></label>
<?php else: ?><p class="muted">PHP / HTML disponível. <a href="/sites?tab=python">Python</a> será liberado após a homologação.</p><?php endif ?>
<details><summary>Opções avançadas (opcional)</summary><label>Nome interno <input name="slug" maxlength="20" pattern="[a-z][a-z0-9-]{1,18}[a-z0-9]" placeholder="Deixe vazio para gerar automaticamente"></label>
<label>Ambiente <select name="visibility"><option value="public">Público</option><option value="local">Teste local (.test)</option></select></label></details>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo a criação e publicação deste endereço.</label>

<button>Adicionar site</button></form>
<h3>Subdomínio por nome</h3>
<?php if (!$bases): ?><p class="muted">Configure uma <a href="/sites?tab=cloudflare">zona Cloudflare autorizada</a> para cadastrar subdomínios somente pelo nome.</p><?php else: ?>
<form method="post" action="/sites?tab=sites"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="site.add"><input type="hidden" name="site_type" value="subdomain"><input type="hidden" name="visibility" value="public">
<label>Nome do subdomínio <input name="prefix" required maxlength="63" pattern="[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?" placeholder="loja"></label>
<label>Domínio base <select name="parent_domain" required><?php foreach ($bases as $base): ?><option value="<?= html($base) ?>"><?= html($base) ?></option><?php endforeach ?></select></label>
<?php if($pythonReady): ?><label>Tipo de aplicação <select name="runtime"><option value="php">PHP / HTML</option><option value="python-wsgi">Python WSGI</option><option value="python-asgi">Python ASGI</option></select></label><?php endif ?>
<p class="muted">Exemplo: loja + <?= html($bases[0]) ?> = loja.<?= html($bases[0]) ?>. Cada site terá sua conta e pasta isoladas.</p>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo criar e publicar este subdomínio.</label>
<button>Adicionar subdomínio</button></form>
<?php endif ?>
<p class="muted">Em VPS de 1 GB, recomendamos um domínio principal e subdomínios conforme memória disponível. Um segundo domínio depende da mesma análise de recursos. A conta isolada e a pasta serão criadas automaticamente. Para sites públicos, o painel configura o DNS, publica HTTP e ativa SSL quando a zona e os componentes estiverem disponíveis. O teste local não altera DNS.</p></article>
<article id="hospedagem" data-live-panel="sites"><h2>Meus sites</h2>
<?php
$job=$_GET['hosting_job']??null;$proof=$_GET['hosting_proof']??null;$queueBusy=false;
if ($job!==null||$proof!==null) {
    try {
        $state=\VpsControl\SiteDataJobs::hostingStatus($job,$proof,$session);
        $label=['queued'=>'Na fila','running'=>'Em execução','done'=>'Concluído','failed'=>'Falha; tente novamente','review'=>'Revisão necessária','unknown'=>'Indisponível'][$state];
        $queueBusy=in_array($state,['queued','running'],true);
        echo '<p role="status">'.html($label).'</p>';
        if ($queueBusy) echo '<p><a href="/sites?tab=sites&amp;hosting_job='.html($job).'&amp;hosting_proof='.html($proof).'#hospedagem">Atualizar estado</a></p>';
    } catch(Throwable) { echo '<p role="status">Consulta indisponível.</p>'; }
}
$steps=['starting'=>'Preparando','reserve'=>'Criando conta e pasta','runtime'=>'Preparando Python','runtime-capacity'=>'Memória insuficiente para Python; preserve a margem de segurança','dns'=>'Configurando DNS','dns-wait'=>'Aguardando propagação DNS','http'=>'Publicando HTTP','http-capacity'=>'Memória insuficiente para publicar; preserve a margem de segurança','ssl'=>'Ativando SSL','remove'=>'Removendo site','complete'=>'Concluído'];
?>
<span hidden data-live-pending="<?= $queueBusy||array_filter($publicationStatus,static fn($item)=>($item['status']??null)==='running')?'1':'0' ?>"></span>
<p class="muted" data-live-notice aria-live="polite">O status é atualizado automaticamente.</p>
<p class="muted"><a href="/sites?tab=sites#hospedagem">Atualizar status</a> · A renovação SSL é automática nos sites com certificado verificado.</p>
<?php if (!$sites): ?><p class="muted">Nenhum site cadastrado.</p><?php else: ?><div class="table-wrap"><table><thead><tr><th>Endereço</th><th>Pasta pública</th><th>Ambiente</th><th>Publicação</th><th>SSL</th><th>Ações</th></tr></thead><tbody>
<?php foreach($sites as $s):
$local=(int)$s['local_only']===1;$pub=$publicationStatus[$s['slug']]??null;$ssl=$tlsStatus[$s['slug']]??null;
$removal=($pub['stage']??null)==='remove';
$validSsl=!$removal&&$ssl!==null&&$ssl['expires_at']>time();$status=$pub['status']??null;
$label=$pub?match($status){'done'=>$local?'Conta preparada':($validSsl?'Publicado com SSL':'Publicado (SSL não verificado)'),'running'=>$steps[$pub['stage']],'failed'=>'Falha: '.$steps[$pub['stage']],'review'=>'Revisão necessária: '.$steps[$pub['stage']],default=>'Indisponível'}:($s['state']==='draft'?'Aguardando publicação':($s['state']==='active'?($validSsl?'Publicado com SSL':'SSL não verificado'):($local?'Conta preparada':'Aguardando publicação')));
$canRemove=!$queueBusy&&!$removal&&!in_array($status,['running','review'],true);
$canResumeRemoval=!$queueBusy&&$removal&&$status==='review';
$removalReasons=['inventory'=>'Inventário ou outra operação pendente','sftp'=>'SFTP ou recurso opcional ainda ativo','account'=>'Conta, arquivos ou processo do site','checkpoint'=>'Histórico de remoção anterior','http'=>'Configuração HTTP ou PHP não comprovada','renewal'=>'Certificado ou renovação SSL','dns'=>'Propriedade/estado do DNS','deactivate'=>'Desativação do serviço','quarantine'=>'Quarentena de arquivos','commit'=>'Exclusão do inventário','unknown'=>'Operação interrompida'];
$removalReason=$removal&&$status==='review'?($removalReasons[$pub['removal_reason']??'unknown']??'Operação interrompida'):null;
$runtime=$s['runtime']??'php';
$retry=($runtime==='php'||$pythonReady)&&!$queueBusy&&!$removal&&($status==='failed'||($status==='review'&&in_array($pub['stage'],$runtime==='php'?['http','ssl']:['runtime','http','ssl'],true))||($status===null&&($s['state']==='draft'||($s['state']==='reserved'&&!$local)||($s['state']==='active'&&!$local&&!$validSsl))));
?><tr><td><?php if($validSsl): ?><a href="<?= html('https://'.$s['primary_domain'].'/') ?>" target="_blank" rel="noopener noreferrer"><?= html($s['primary_domain']) ?></a><?php else: ?><?= html($s['primary_domain']) ?><?php endif ?></td><td><?php if($s['state']!=='draft'): ?><small><?= html('/srv/vps-control/sites/'.$s['slug'].'/public') ?></small><?php else: ?>Aguardando criação<?php endif ?></td><td><?= $local?'Teste local':'Público' ?></td><td><span class="badge <?= $status==='done'||$validSsl?'active':'reserved' ?>"><?= html($label) ?></span><?php if($removalReason!==null): ?><br><small>Etapa: <?= html($removalReason) ?></small><?php endif ?><?php if($pub): ?><br><small><?= html(\VpsControl\DisplayTime::format('d/m/Y H:i',$pub['updated_at'])) ?> (Brasília)</small><?php endif ?></td><td><?php if ($ssl&&!$removal): ?><span class="badge <?= $validSsl?'active':'reserved' ?>"><?= $validSsl?'Verificado':'Expirado' ?></span><br><small>Validade: <?= html(\VpsControl\DisplayTime::format('d/m/Y',$ssl['expires_at'])) ?></small><?php elseif(!$local&&$s['state']==='active'): ?>Não verificado<?php else: ?>-<?php endif ?></td><td>
<?php if($retry): ?><details><summary><?= $status==='review'?'Verificar e tentar novamente':'Tentar novamente' ?></summary><form method="post" action="/sites?tab=sites"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="hosting.submit"><input type="hidden" name="action" value="publish"><input type="hidden" name="slug" value="<?= html($s['slug']) ?>"><label><input type="checkbox" name="confirm" value="yes" required> Confirmo a tentativa</label><button>Tentar novamente</button></form></details><?php elseif($status==='review'): ?><small>Confira a revisão antes de repetir.</small><?php endif ?>
<?php if($canRemove||$canResumeRemoval): ?><details><summary><?= $canResumeRemoval?'Verificar e concluir exclusão':'Excluir site' ?></summary><form method="post" action="/sites?tab=sites"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="hosting.submit"><input type="hidden" name="action" value="<?= $canResumeRemoval?'remove-resume':'remove' ?>"><input type="hidden" name="slug" value="<?= html($s['slug']) ?>"><p><?= $canResumeRemoval?'O servidor verifica se a tentativa anterior parou antes de alterar recursos, ou se há um ponto seguro de retomada. Se não houver prova suficiente, os arquivos permanecerão protegidos e a etapa da falha será informada.':'A publicação e os aliases serão removidos. Os arquivos ficam em quarentena privada; DNS externo e certificados são preservados. A exclusão não pode ser repetida automaticamente.' ?></p><label>Digite <?= html($s['primary_domain']) ?> <input name="domain_confirm" required maxlength="253" autocomplete="off" spellcheck="false"></label><button><?= $canResumeRemoval?'Confirmar retomada':'Excluir site' ?></button></form></details><?php elseif(!$retry&&$status!=='review'): ?>-<?php endif ?></td></tr><?php endforeach ?></tbody></table></div><?php endif ?></article>
<?php elseif($tab==='cloudflare'): ?>
<article id="hospedagem"><h2>Integração Cloudflare</h2>
<p class="muted">Cadastre uma zona uma única vez. Os novos domínios ou subdomínios dessa zona poderão configurar DNS automaticamente. Use um token de API restrito à zona com DNS Edit e Zone Read; nunca a chave global.</p>
<?php
$zones=\VpsControl\SiteDataJobs::cloudflareZones();$cfState=\VpsControl\SiteDataJobs::cloudflareState();
$job=$_GET['hosting_job']??null;$proof=$_GET['hosting_proof']??null;
if ($job!==null||$proof!==null) {
    try {
        $state=\VpsControl\SiteDataJobs::hostingStatus($job,$proof,$session);
        $label=['queued'=>'Na fila','running'=>'Em execução','done'=>'Concluído','failed'=>'Recusado','review'=>'Revisão necessária','unknown'=>'Indisponível'][$state];
        echo '<p role="status">'.html($label).'</p>';
        if (in_array($state,['queued','running'],true)) echo '<p><a href="/sites?tab=cloudflare&amp;hosting_job='.html($job).'&amp;hosting_proof='.html($proof).'#hospedagem">Atualizar estado</a></p>';
    } catch(Throwable) { echo '<p role="status">Consulta indisponível.</p>'; }
}
?>
<?php if ($zones===null): ?>
<p role="status">Consulta de zonas indisponível. Nenhuma credencial é exibida ou substituída.</p><?php if($cfState==='configured'): ?><p>Uma credencial legada está armazenada; aguarde a atualização do serviço para autorizar a zona.</p><?php endif ?>
<?php elseif(!$zones): ?><p class="muted">Nenhuma zona configurada.</p>
<?php else: ?><div class="table-wrap"><table><thead><tr><th>Zona</th><th>Escopo</th><th>Ações</th></tr></thead><tbody>
<?php foreach($zones as $zone): ?><tr><td><?= html($zone['zone_name']) ?><br><small><?= html($zone['zone_id']) ?></small></td><td><span class="badge <?= $zone['mode']==='zone'?'active':'reserved' ?>"><?= $zone['mode']==='zone'?'Automático por zona':'Limitado aos sites anteriores' ?></span></td><td>
<?php if($zone['legacy']&&$zone['mode']==='allowlist'): ?><details><summary>Autorizar novos sites da zona</summary><form method="post" action="/sites?tab=cloudflare" autocomplete="off"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="hosting.submit"><input type="hidden" name="action" value="dns-zone-enable"><p>Reutiliza a credencial existente, sem solicitar outro token. Autoriza somente futuros endereços cadastrados desta zona. Não altera DNS existente.</p><label><input type="checkbox" name="confirm" value="yes" required> Confirmo a autorização desta zona</label><button>Autorizar zona</button></form></details><?php else: ?>Configurada<?php endif ?></td></tr><?php endforeach ?></tbody></table></div><?php endif ?></article>
<article><h2>Adicionar zona</h2>
<?php if(!\VpsControl\SiteDataJobs::cloudflareIngressReady()): ?><p role="status">Chave pública de configuração ainda indisponível.</p><?php else: ?>
<form method="post" action="/sites?tab=cloudflare" autocomplete="off">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="hosting.submit"><input type="hidden" name="action" value="dns-zone-configure">
<label>Zona Cloudflare <input name="zone_name" required maxlength="253" placeholder="exemplo.com.br"></label>
<label>ID da zona (Zone ID) <input name="zone_id" required maxlength="32" pattern="[a-f0-9]{32}" autocomplete="off"></label>
<label>Token de API <input type="password" name="api_token" required minlength="20" maxlength="200" autocomplete="new-password" spellcheck="false"></label>
<p class="muted">A credencial é cifrada e armazenada no servidor. O cadastro verifica a zona, sem criar ou alterar DNS até publicar um novo site.</p>
<label><input type="checkbox" name="confirm" value="yes" required> Autorizo a publicação automática de novos endereços cadastrados nesta zona.</label><button>Salvar zona</button></form><?php endif ?></article>
<?php elseif($tab==='backups'): ?>
<article id="site-backup" data-live-panel="backups"><h2>Backup criptografado do site</h2>
<p>Crie backups de sites reservados ou de sites PHP publicados com pausa temporária autorizada. Verificação e restauração de sites reservados estão disponíveis. A restauração de sites PHP publicados, quando liberada, exige pausa temporária e confirmação. Backup de aplicações Python ativas e envio externo ainda exigem homologação. <a href="/admin#backups">Backups do banco do painel</a> são separados.</p>
<?php
$bkJob=$_GET['site_backup_job']??null;$bkProof=$_GET['site_backup_proof']??null;$bkStatus=['status'=>'unknown'];
if($bkJob!==null){try{$bkStatus=\VpsControl\SiteDataJobs::siteBackupStatus($bkJob,$bkProof,$session);}catch(Throwable){}}
$bkInfo=\VpsControl\SiteDataJobs::siteBackupInfo();$bkReady=$bkInfo['status'];
$bkBusy=in_array($bkStatus['status'],['queued','running'],true);$bkPlan=$bkStatus['plan']??null;$bkResult=$bkStatus['result']??null;$bkInventory=$bkStatus['inventory']??null;
$bkEligible=array_filter($sites,static fn($s)=>in_array($s['state'],['reserved','active'],true));
$bkLabels=['swap'=>'O worker não comprovou o isolamento de dados temporários da swap.','capacity'=>'Memória ou espaço insuficiente para o limite escolhido.',
'key-exists'=>'O site já possui chave; não será substituída.','busy'=>'Outra operação em andamento.','blocked'=>'Conclua a revisão administrativa.',
'stale'=>'Plano mudou; verifique novamente.','unavailable'=>'Preparo ou orçamento indisponível.','initialized'=>'Armazenamento seguro preparado. Agora crie a chave deste site.','key-created'=>'Chave privada criada. Agora o site pode receber backups.',
'created'=>'Backup criptografado e verificado, sem sobrescrever arquivo anterior.','verified'=>'Restauração de teste validada em área isolada. O site original não foi alterado.','restored'=>'Restauração concluída e verificada. Os diretórios originais foram preservados.','restore-rolled-back'=>'Restauração recusada e revertida. Os diretórios originais continuam no site.'];
?>
<span hidden data-live-pending="<?= $bkBusy?'1':'0' ?>"></span>
<?php if($bkBusy): ?><p role="status" data-live-notice><?= $bkStatus['status']==='queued'?'Na fila':'Em execução' ?>. O resultado será atualizado automaticamente.</p>
<?php elseif(isset($bkLabels[$bkResult??''])): ?><p role="status"><?= html($bkLabels[$bkResult]) ?></p>
<?php if($bkResult==='created'): ?><p>Arquivos: <?= (int)$bkStatus['files'] ?> · Bytes: <?= (int)$bkStatus['bytes'] ?><br>Identificador: <code><?= html($bkStatus['archive']) ?></code></p><?php endif ?>
<?php elseif($bkStatus['status']==='review'): ?><p role="status">Revisão necessária. Não repita; o histórico e os dados foram preservados.</p>
<?php elseif($bkJob!==null&&$bkPlan===null&&$bkInventory===null): ?><p role="status">Resultado indisponível.</p><?php endif ?>
<?php if(is_array($bkPlan)): ?>
<?php require_once __DIR__.'/../app/ComponentJobs.php';$bkOverview=\VpsControl\ComponentJobs::overview();$bkCanApply=($bkOverview['available']??false)===true&&!$bkOverview['blocked']&&$bkOverview['pending_age']===null; ?>
<p>Plano: <b><?= match($bkPlan['operation']){'initialize'=>'Preparar armazenamento','key'=>'Criar chave do site','verify'=>'Verificar restauração (não altera o site)','restore'=>'Restaurar cópia (substitui dados do site reservado)','active-backup'=>'Backup PHP ativo com manutenção temporária','active-restore'=>'Restaurar PHP ativo com pausa e retomada',default=>'Criar backup'} ?></b> · Site <b><?= html($bkPlan['site']) ?></b><?php if(in_array($bkPlan['operation'],['backup','active-backup'],true)): ?> · Até <?= (int)intdiv($bkPlan['admitted_bytes'],1048576) ?> MiB<?php endif ?>.</p>
<?php if($bkCanApply&&$bkReady===($bkPlan['operation']==='initialize'?'not-prepared':'prepared')): ?><form method="post" action="/sites?tab=backups">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.site"><input type="hidden" name="action" value="backup-site-apply">
<input type="hidden" name="plan_job" value="<?= html($bkJob) ?>"><input type="hidden" name="plan_proof" value="<?= html($bkProof) ?>"><input type="hidden" name="approval" value="<?= html($bkPlan['approval']) ?>">
<label><input type="checkbox" name="snapshot" value="yes" required> Possuo snapshot real de recuperação, inclusive das chaves.</label>
<?php if($bkPlan['operation']==='restore'): ?>
<p role="alert">Esta operação substitui os arquivos e SQLite do site reservado pelos da cópia selecionada. Os diretórios anteriores serão preservados em área privada. Cópia: <code><?= html($bkPlan['archive_id']) ?></code>.</p>
<label><input type="checkbox" name="confirm" value="replace-and-retain" required> Confirmo substituir os dados deste site pela cópia selecionada e preservar os originais.</label>
<?php elseif($bkPlan['operation']==='active-restore'): ?><p role="alert">O site ficará temporariamente indisponível. A cópia selecionada substituirá os arquivos e SQLite, preservando os diretórios anteriores. Acesso SFTP ativo ou banco opcional impede a operação.</p><label><input type="checkbox" name="confirm" value="pause-replace-resume" required> Autorizo pausar o site, substituir seus dados pela cópia selecionada e retomar a publicação preservando os originais.</label>
<?php elseif($bkPlan['operation']==='active-backup'): ?><p role="alert">O site PHP selecionado ficará temporariamente em manutenção enquanto o backup é criado. O painel retoma a configuração anterior antes de publicar a cópia. Acesso SFTP ativo ou banco opcional impedem esta operação.</p><label><input type="checkbox" name="confirm" value="pause-and-resume" required> Autorizo a pausa temporária deste site e a retomada da publicação.</label>
<?php else: ?><label><input type="checkbox" name="confirm" value="yes" required> Confirmo apenas a operação do plano.</label><?php endif ?>
<button>Confirmar plano</button></form>
<?php else: ?><p>Resolva a revisão administrativa ou aguarde a fila antes de confirmar.</p><?php endif ?>
<?php endif ?>
<?php if(is_array($bkInventory)): ?>
<?php $bkCanRestore=(bool)array_filter($sites,static fn($s)=>$s['slug']===$bkInventory['site']&&$s['state']==='reserved');
$bkActiveRestore=(int)trim((string)@file_get_contents(dirname(__DIR__,2).'/BUILD'))>=289
    &&(bool)array_filter($sites,static fn($s)=>$s['slug']===$bkInventory['site']&&$s['state']==='active'&&($s['runtime']??'php')==='php'&&(int)$s['local_only']===0); ?>
<h3>Cópias registradas · <?= html($bkInventory['site']) ?></h3><p class="muted">Metadados da cópia. <?php if($bkCanRestore): ?>Use Verificar restauração para conferir o conteúdo criptografado sem alterar o site.<?php elseif($bkActiveRestore): ?>Restauração ativa exige manutenção temporária autorizada.<?php else: ?>Verificação e restauração desta cópia exigem site reservado ou compatibilidade com restauração PHP ativa.<?php endif ?></p>
<?php if(isset($bkInventory['history_remaining'])): ?><p class="muted">Vagas restantes no histórico global de backups: <strong><?= (int)$bkInventory['history_remaining'] ?></strong> de 64. Inclui operações registradas de todos os sites; não é espaço livre em disco. <?= $bkInventory['history_remaining']===0?'Limite atingido: novos backups exigem revisão de retenção; nenhuma cópia será apagada automaticamente.':'Outras travas de capacidade e segurança continuam aplicáveis.' ?></p><?php endif ?>
<?php if(!$bkInventory['archives']): ?><p>Nenhuma cópia registrada nesta página.</p><?php else: ?><div class="table-wrap"><table><thead><tr><th>Data</th><th>Arquivos</th><th>Tamanho cifrado</th><th>Ação</th></tr></thead><tbody>
<?php foreach($bkInventory['archives'] as $bkArchive): ?><tr><td><?= html(\VpsControl\DisplayTime::format('d/m/Y H:i',$bkArchive['recorded_at'])) ?></td><td><?= (int)$bkArchive['files'] ?></td><td><?= number_format($bkArchive['encrypted_bytes']/1048576,2,',','.') ?> MiB</td><td>
<?php if($bkReady==='prepared'&&$bkCanRestore): ?><form method="post" action="/sites?tab=backups"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.site"><input type="hidden" name="action" value="backup-site-plan"><input type="hidden" name="backup_operation" value="verify"><input type="hidden" name="slug" value="<?= html($bkInventory['site']) ?>"><input type="hidden" name="archive_id" value="<?= html($bkArchive['archive_id']) ?>"><button>Verificar restauração</button></form>
<form method="post" action="/sites?tab=backups"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.site"><input type="hidden" name="action" value="backup-site-plan"><input type="hidden" name="backup_operation" value="restore"><input type="hidden" name="slug" value="<?= html($bkInventory['site']) ?>"><input type="hidden" name="archive_id" value="<?= html($bkArchive['archive_id']) ?>"><button>Planejar restauração</button></form><?php elseif($bkReady==='prepared'&&$bkActiveRestore): ?>
<form method="post" action="/sites?tab=backups"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.site"><input type="hidden" name="action" value="backup-site-plan"><input type="hidden" name="backup_operation" value="active-restore"><input type="hidden" name="slug" value="<?= html($bkInventory['site']) ?>"><input type="hidden" name="archive_id" value="<?= html($bkArchive['archive_id']) ?>"><button>Planejar restauração com manutenção</button></form><?php endif ?>
</td></tr><?php endforeach ?></tbody></table></div><?php endif ?>
<?php if($bkInventory['next']!==null): ?><form method="post" action="/sites?tab=backups"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.site"><input type="hidden" name="action" value="backup-site-list"><input type="hidden" name="slug" value="<?= html($bkInventory['site']) ?>"><input type="hidden" name="offset" value="<?= (int)$bkInventory['next'] ?>"><button>Próxima página</button></form><?php endif ?>
<?php endif ?>
<?php if(!$bkBusy&&$bkEligible&&$bkReady==='prepared'): ?><form method="post" action="/sites?tab=backups"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.site"><input type="hidden" name="action" value="backup-site-list"><input type="hidden" name="offset" value="0"><label>Ver cópias de <select name="slug" required><?php foreach($bkEligible as $s): ?><option value="<?= html($s['slug']) ?>"><?= html($s['primary_domain']) ?></option><?php endforeach ?></select></label><button>Listar backups</button></form><?php endif ?>
<?php if(!$bkBusy&&$bkEligible&&in_array($bkReady,['not-prepared','prepared'],true)): ?>
<form method="post" action="/sites?tab=backups"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="backup.site"><input type="hidden" name="action" value="backup-site-plan">
<label>Site <select name="slug" required><?php foreach($bkEligible as $s): ?><option value="<?= html($s['slug']) ?>"><?= html($s['primary_domain']) ?></option><?php endforeach ?></select></label>
<label>Operação <select name="backup_operation"><?php if($bkReady==='not-prepared'): ?><option value="initialize">Preparar armazenamento (uma vez)</option><?php else: ?><option value="key">Criar chave do site (uma vez)</option><option value="backup">Criar backup de site reservado</option><option value="active-backup">Criar backup PHP ativo (manutenção)</option><?php endif ?></select></label>
<label>Limite de dados <select name="mib"><?php foreach([1,4,8,16,32] as $limit): ?><option value="<?= $limit ?>"<?= $limit===8?' selected':'' ?>><?= $limit ?> MiB</option><?php endforeach ?></select></label><button>Verificar plano (somente leitura)</button></form>
<?php elseif(!in_array($bkReady,['not-prepared','prepared'],true)): ?>
<?php $bkReasons=['storage-base'=>'Diretório administrativo de armazenamento não comprovado.',
'active-recovery'=>'Há uma operação de site ativo que exige recuperação administrativa.',
'log-recovery'=>'Há uma migração de logs que exige revisão.',
'legacy-layout'=>'Foi encontrado armazenamento de uma versão anterior; precisa de revisão.',
'partial-setup'=>'O preparo do armazenamento está incompleto ou diverge do esperado.',
'cipher-account'=>'A identidade exclusiva de criptografia não foi comprovada.',
'setup-journal'=>'O histórico de preparo exige revisão administrativa.',
'review-unknown'=>'O histórico do worker exige revisão.',
'projection-missing'=>'O worker ainda não publicou seu estado.',
'projection-invalid'=>'O estado publicado pelo worker não pôde ser validado.',
'projection-version'=>'O worker ainda não registrou a versão atual.',
'projection-stale'=>'O worker não atualizou seu estado recentemente.',
'agent-unavailable'=>'O agente não respondeu com um estado válido.']; ?>
<p role="status"><?= html($bkReady==='review'?'Revisão necessária.':'Serviço de backup indisponível.') ?> <?= html($bkReasons[$bkInfo['reason']]) ?> Nenhuma operação foi iniciada.</p>
<p><a href="/sites?tab=backups">Atualizar diagnóstico</a> · <a href="/admin?section=components">Componentes</a></p><?php elseif(!$bkEligible): ?><p>Nenhuma conta de site disponível.</p><?php endif ?></article>

<?php elseif($tab==='updates'): ?>
<article data-live-panel="updates"><h2>Atualizações de código (QA)</h2><p><strong>Versão instalada: <?= $release ?></strong></p><p class="muted">Canal de homologação GitHub. O servidor baixa apenas a revisão exata com testes aprovados, verifica o pacote, preserva dados e permite restauração do código se houver falha. Não atualiza produção.</p>
<?php $qa=\VpsControl\SiteDataJobs::qaInfo();$qaAuto=$qa['auto']??'unavailable';$qaBusy=false;$qaState=[];
if (isset($_GET['qa_job'])) {
    try {$qaState=\VpsControl\SiteDataJobs::qaStatus($_GET['qa_job'],$_GET['qa_proof']??null,$session);$qaBusy=in_array($qaState['status'],['queued','running'],true);
        $qaLabels=['queued'=>'Na fila','running'=>'Em atualização','done'=>'Concluído','failed'=>'Recusado ou código restaurado','review'=>'Revisão necessária','unknown'=>'Indisponível'];
        $caption=$qaLabels[$qaState['status']];
        if ($qaState['status']==='done') $caption=array_key_exists('latest',$qaState)?'Busca concluída':(isset($qaState['build'])?'Instalação concluída':'Configuração concluída');
        echo '<p role="status">'.html($caption).(isset($qaState['build'])?' · Build '.html($qaState['build']):'').'</p>';
        if ($qaBusy) echo '<p><a href="/sites?tab=updates&amp;qa_job='.html($_GET['qa_job']).'&amp;qa_proof='.html($_GET['qa_proof']).'">Atualizar status</a></p>';
    } catch(Throwable) {echo '<p role="status">Consulta indisponível.</p>';}
}
?>
<span hidden data-live-pending="<?= $qaBusy||in_array($qaAuto,['checking','installing'],true)?'1':'0' ?>"></span><p class="muted" data-live-notice aria-live="polite">O status é atualizado automaticamente.</p>
<?php if(!$qa['enabled']): ?><p role="status">Atualizador protegido ainda não instalado. Nenhum acesso externo é aberto.</p>
<?php elseif(!$qa['configured']): ?>
<p>Configure uma credencial <strong>fine-grained</strong> exclusiva do repositório <code>uilian-caetano/vps-control</code>, com Actions: leitura e Metadata: leitura. Não use chave global ou permissões de escrita. A credencial é cifrada e armazenada no servidor.</p>
<?php if(!$qaBusy): ?><form method="post" action="/sites?tab=updates" autocomplete="off"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="qa.submit"><input type="hidden" name="action" value="configure"><label>Token de leitura GitHub <input name="github_token" type="password" required maxlength="252" autocomplete="new-password" spellcheck="false"></label><label><input type="checkbox" name="confirm" value="yes" required> Autorizo armazenar a credencial de leitura</label><button>Configurar acesso</button></form><?php endif ?>
<?php else: ?><p><span class="badge active">Credencial configurada</span> · Nenhuma credencial exibida.</p>
<section aria-label="Atualização automática"><h3>Atualização automática QA</h3>
<?php $autoLabels=['disabled'=>'Desativada','waiting'=>'Ativada · aguardando busca','checking'=>'Procurando versão aprovada','installing'=>'Instalando automaticamente','blocked'=>'Pausada · revisão necessária','unavailable'=>'Indisponível']; ?>
<p><span class="badge <?= $qaAuto==='waiting'?'active':'reserved' ?>"><?= html($autoLabels[$qaAuto]??'Indisponível') ?></span><?php if(isset($qa['auto_build'])): ?> · Última tentativa: build <?= html($qa['auto_build']) ?><?php endif ?><?php if($qaAuto==='waiting'&&($qa['auto_next_check']??0)>0): ?> · Próxima busca: <?= html(\VpsControl\DisplayTime::format('d/m H:i',$qa['auto_next_check'])) ?> (Brasília)<?php endif ?></p>
<?php if(isset($qa['auto_result'],$qa['auto_checked_at'])): $resultLabels=['done'=>'Instalação verificada','blocked'=>'Pausada: revisão necessária','current'=>'Nenhuma versão posterior aprovada','check_failed'=>'Consulta indisponível; nova tentativa agendada','disk'=>'Espaço em disco insuficiente; nova tentativa agendada','outside_window'=>'Janela diária encerrada; próxima verificação agendada','busy'=>'Aguardando outras operações']; ?>
<p class="muted">Última verificação: <?= html(\VpsControl\DisplayTime::format('d/m H:i',$qa['auto_checked_at'])) ?> (Brasília) · <?= html($resultLabels[$qa['auto_result']]) ?></p><?php endif ?>
<p class="muted">Somente QA. Procura um pacote aprovado, faz backup, verifica a instalação e pausa após falha ou restauração. Não repete a mesma revisão automaticamente.</p>
<?php if(isset($qa['auto_mode'])): ?><p>Agenda: <?= $qa['auto_mode']==='daily'?'Diária, às '.html($qa['auto_time']).' (Brasília)':'A cada 15 minutos (testes)' ?></p><?php endif ?>
<?php if(!$qaBusy&&in_array($qaAuto,['disabled','waiting'],true)&&isset($qa['auto_mode'])): ?>
<details><summary>Escolher horário das atualizações</summary>
<form method="post" action="/sites?tab=updates">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="qa.submit"><input type="hidden" name="action" value="auto-schedule">
<label>Frequência <select name="mode"><option value="interval"<?= $qa['auto_mode']==='interval'?' selected':'' ?>>A cada 15 minutos (testes)</option><option value="daily"<?= $qa['auto_mode']==='daily'?' selected':'' ?>>Uma vez por dia</option></select></label>
<label>Horário diário (Brasília) <input type="time" name="time" value="<?= html($qa['auto_time']??'23:00') ?>" step="60"></label><p class="muted">A janela diária dura uma hora. Se não puder executar nessa janela, aguarda o dia seguinte. Alterar a agenda não ativa a atualização automática se ela estiver desativada.</p>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo alterar a agenda de atualizações QA.</label><button>Salvar agenda</button></form></details><?php endif ?>
<?php if(!$qaBusy&&in_array($qaAuto,['disabled','blocked','waiting'],true)): $turnOff=$qaAuto==='waiting'; ?>
<form method="post" action="/sites?tab=updates"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="qa.submit"><input type="hidden" name="action" value="<?= $turnOff?'auto-disable':'auto-enable' ?>"><label><input type="checkbox" name="confirm" value="yes" required> <?= $turnOff?'Confirmo desativar as atualizações automáticas.':'Autorizo instalar automaticamente futuras builds QA aprovadas.' ?></label><button><?= $turnOff?'Desativar atualização automática':'Ativar atualização automática' ?></button></form><?php endif ?></section>
<?php if(!$qaBusy&&!in_array($qaAuto,['checking','installing'],true)): ?>
<form method="post" action="/sites?tab=updates"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="qa.submit"><input type="hidden" name="action" value="check"><button>Buscar atualização aprovada</button></form>
<?php if(($qaState['latest']??null)===false): ?><p>Nenhuma build posterior confirmada neste momento.</p><?php endif ?>
<?php if(($qaState['latest']??false)===true&&($activeBuild===null||strcmp($qaState['build'],$activeBuild)<=0)): ?><p>A versão encontrada já foi instalada ou superada. Busque novamente se desejar.</p><?php elseif(($qaState['latest']??false)===true): ?><p><span class="badge active">Build <?= html($qaState['build']) ?> aprovada</span></p>
<form method="post" action="/sites?tab=updates"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="qa.submit"><input type="hidden" name="action" value="deploy"><input type="hidden" name="sha" value="<?= html($qaState['sha']) ?>"><input type="hidden" name="selection_job" value="<?= html($_GET['qa_job']) ?>"><input type="hidden" name="selection_proof" value="<?= html($_GET['qa_proof']) ?>"><label><input type="checkbox" name="confirm" value="yes" required> Confirmo a instalação da build <?= html($qaState['build']) ?></label><button>Atualizar QA</button></form><?php endif ?>
<details><summary>Revisão específica (avançado)</summary><form method="post" action="/sites?tab=updates"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="qa.submit"><input type="hidden" name="action" value="deploy"><label>Revisão GitHub aprovada (SHA de 40 caracteres) <input name="sha" required maxlength="40" pattern="[a-f0-9]{40}" spellcheck="false"></label><label>Repita a revisão para confirmar <input name="sha_confirm" required maxlength="40" pattern="[a-f0-9]{40}" spellcheck="false"></label><label><input type="checkbox" name="confirm" value="yes" required> Confirmo a atualização da homologação</label><button>Verificar e atualizar QA</button></form></details><?php endif ?>
<?php endif ?><p><a href="https://github.com/uilian-caetano/vps-control/actions" target="_blank" rel="noopener noreferrer">Consultar builds e testes no GitHub</a></p></article>
<?php elseif($tab==='domains'): ?>
<article><h2>Domínios e subdomínios</h2><div class="table-wrap"><table><thead><tr><th>Endereço</th><th>Site</th><th>Tipo</th></tr></thead><tbody>
<?php foreach($sites as $s): foreach(SiteInventory::domains($database,(int)$s['id']) as $e): ?><tr><td><?= html($e['domain']) ?></td><td><?= html($s['primary_domain']) ?></td><td><?= $e['domain']===$s['primary_domain']?'Principal':'Adicional' ?></td></tr><?php endforeach; endforeach ?></tbody></table></div></article>
<article><h2>Vincular outro endereço a um site</h2><p class="muted">Adicione um domínio ou subdomínio a um site em rascunho, sem alterar o DNS.</p>
<?php $drafts=array_filter($sites,static fn($s)=>$s['state']==='draft'); if(!$drafts): ?><p>Nenhum site em rascunho.</p><?php else: ?>
<form method="post" action="/sites?tab=domains"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="domain.add">
<label>Site <select name="site_id" required><?php foreach($drafts as $s): ?><option value="<?= (int)$s['id'] ?>"><?= html($s['primary_domain']) ?></option><?php endforeach ?></select></label>
<label>Novo endereço <input name="domain" required maxlength="253" placeholder="www.exemplo.com.br"></label><button>Vincular endereço</button></form><?php endif ?></article>
<?php elseif($tab==='files'||$tab==='sqlite'||$tab==='logs'): ?>
<article><?= siteDataPanel($database,$session,$tab) ?></article>
<?php if($tab==='sqlite'): ?>
<article id="redis-site"<?= isset($_GET['redis_site_job'])?' data-live-panel="sqlite"':'' ?>><h2>Redis · Cache opcional por site</h2>
<p class="muted">Cache volátil de 32 MiB; reserva de serviço 64 MiB. Socket Unix privado, sem TCP ou senha compartilhada. Não substitui o SQLite. Desativar perde somente o conteúdo do cache, não os bancos ou arquivos do site. A ativação depende de <a href="/admin#redis-qa">homologação local</a> e memória livre.</p>
<?php
$rdJob=$_GET['redis_site_job']??null;$rdProof=$_GET['redis_proof']??null;$rdStatus=['status'=>'unknown'];
if($rdJob!==null){try{$rdStatus=\VpsControl\SiteDataJobs::redisStatus($rdJob,$rdProof,$session);}catch(Throwable){}}
$rdBusy=in_array($rdStatus['status'],['queued','running'],true);$rdPlan=$rdStatus['plan']??null;$rdResult=$rdStatus['result']??null;
$rdLabels=['not-ready'=>'Redis ainda não homologado.','capacity'=>'Capacidade insuficiente; mantenha SQLite.','busy'=>'Outra operação em andamento.',
    'blocked'=>'Conclua a revisão administrativa.','window'=>'Aguarde a próxima atualização QA.','stale'=>'O plano mudou; verifique novamente.',
    'unavailable'=>'Plano indisponível. Verifique homologação, estado do cache e capacidade.','activated'=>'Cache Redis ativado e verificado.','deactivated'=>'Cache Redis retirado e verificado.'];
$rdEligible=array_filter($sites,static fn($s)=>$s['state']==='active'&&(int)$s['local_only']===0);
?>
<span hidden data-live-pending="<?= $rdBusy?'1':'0' ?>"></span>
<?php if($rdBusy): ?><p role="status" data-live-notice><?= $rdStatus['status']==='queued'?'Na fila':'Em execução' ?>. O resultado será atualizado automaticamente.</p>
<?php elseif(isset($rdLabels[$rdResult??''])): ?><p role="status"><?= html($rdLabels[$rdResult]) ?></p>
<?php if($rdResult==='activated'): ?><p>Socket para o próprio processo do site: <code><?= html('/run/vps-redis-'.$rdStatus['site'].'/redis.sock') ?></code></p><?php endif ?>
<?php elseif($rdStatus['status']==='review'): ?><p role="status">Revisão necessária; não repita a operação. O histórico foi preservado.</p>
<?php elseif($rdJob!==null&&$rdPlan===null): ?><p role="status">Resultado indisponível.</p><?php endif ?>
<?php if(is_array($rdPlan)): ?>
<?php require_once __DIR__.'/../app/ComponentJobs.php';$rdOverview=\VpsControl\ComponentJobs::overview();$rdCanApply=($rdOverview['available']??false)===true&&!$rdOverview['blocked']&&$rdOverview['pending_age']===null; ?>

<p>Plano: <b><?= $rdPlan['action']==='activate'?'Ativar':'Desativar' ?> cache</b> · Site <b><?= html($rdPlan['site']) ?></b> · Reserva <?= $rdPlan['memory_mib'] ?> MiB · Volátil.</p>
<?php if($rdCanApply): ?>
<form method="post" action="/sites?tab=sqlite">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="redis.site"><input type="hidden" name="action" value="redis-apply">
<input type="hidden" name="plan_job" value="<?= html($rdJob) ?>"><input type="hidden" name="plan_proof" value="<?= html($rdProof) ?>"><input type="hidden" name="approval" value="<?= html($rdPlan['approval']) ?>">
<label><input type="checkbox" name="snapshot" value="yes" required> Possuo snapshot de recuperação.</label>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo <?= $rdPlan['action']==='activate'?'ativar somente o cache Redis desse site':'desativar o cache Redis e perder seu conteúdo volátil' ?>.</label>
<button>Confirmar plano</button>
</form>
<?php else: ?><p>Resolva a revisão administrativa ou aguarde a fila antes de confirmar.</p><?php endif ?>
<?php endif ?>
<?php if(!$rdBusy&&$rdEligible): ?>
<form method="post" action="/sites?tab=sqlite"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="redis.site"><input type="hidden" name="action" value="redis-plan">
<label>Site <select name="slug" required><?php foreach($rdEligible as $s): ?><option value="<?= html($s['slug']) ?>"><?= html($s['primary_domain']) ?></option><?php endforeach ?></select></label>
<label>Operação <select name="cache_action"><option value="activate">Ativar cache</option><option value="deactivate">Desativar cache</option></select></label><button>Verificar plano (somente leitura)</button>
</form>
<?php endif ?></article>
<article id="maria-tenant"<?= isset($_GET['maria_job'])?' data-live-panel="sqlite"':'' ?>><h2>MariaDB · Banco persistente por site</h2>
<p class="muted">A partir de um <a href="/admin#mariadb">host MariaDB dedicado e homologado</a>, cada site público ativo pode ter um banco exclusivo acessível somente pelo seu usuário Unix. Sem senha compartilhada ou porta externa. SQLite continua disponível. Remover um site com MariaDB exige backup e retirada do banco separadamente.</p>
<?php
require_once __DIR__.'/../app/Capacity.php';
require_once __DIR__.'/../app/ComponentJobs.php';
$maLite=\VpsControl\Capacity::inventory()['ram']<1800;$maJob=$_GET['maria_job']??null;$maProof=$_GET['maria_proof']??null;$maState=['status'=>'unknown'];
if($maJob!==null){try{$maState=\VpsControl\SiteDataJobs::mariaStatus($maJob,$maProof,$session);}catch(Throwable){}}
$maBusy=in_array($maState['status'],['queued','running'],true);$maPlan=$maState['plan']??null;$maResult=$maState['result']??null;
$maEligible=array_filter($sites,static fn($s)=>$s['state']==='active'&&(int)$s['local_only']===0);
$maLabels=['capacity'=>'Perfil Lite incompatível com MariaDB.','not-ready'=>'Host MariaDB não homologado.','review'=>'Revisão necessária; não repita.',
    'exists'=>'Já existe um banco para o site; verifique o inventário.','busy'=>'Outra operação em andamento.','blocked'=>'Conclua a revisão administrativa.',
    'window'=>'Aguarde a atualização QA.','stale'=>'Plano alterado; verifique novamente.','unavailable'=>'Plano indisponível.',
    'tenant-created'=>'Banco dedicado criado e verificado localmente.'];
?>
<span hidden data-live-pending="<?= $maBusy?'1':'0' ?>"></span>
<?php if($maBusy): ?><p role="status" data-live-notice><?= $maState['status']==='queued'?'Na fila':'Em execução' ?>. O resultado será atualizado automaticamente.</p>
<?php elseif($maResult!==null&&isset($maLabels[$maResult])): ?><p role="status"><?= html($maLabels[$maResult]) ?></p>
<?php if($maResult==='tenant-created'): ?><p>Banco <code><?= html('vps-'.$maState['site']) ?></code> · Usuário <code><?= html('vps-site-'.$maState['site']) ?></code> · Socket <code>/run/vps-control-mariadb/mariadb.sock</code> · autenticação Unix. A conexão é feita pelo processo do próprio site.</p><?php endif ?>
<?php elseif($maState['status']==='review'): ?><p role="status">Revisão administrativa necessária; não repita. Dados persistentes preservados.</p>
<?php elseif($maJob!==null&&$maPlan===null): ?><p role="status">Resultado indisponível.</p><?php endif ?>
<?php if($maLite): ?><p>Esta VPS é perfil Lite (MariaDB exige 1800 MiB). Use SQLite.</p>
<?php elseif(!$maBusy): ?>
<?php if(is_array($maPlan)&&$maPlan['scope']==='tenant'): $maOverview=\VpsControl\ComponentJobs::overview();$maCanApply=($maOverview['available']??false)===true&&!$maOverview['blocked']&&$maOverview['pending_age']===null; ?>
<p>Plano: criar banco <b><?= html($maPlan['database']) ?></b> para <b><?= html($maPlan['site']) ?></b>, acesso pelo usuário Unix <code><?= html($maPlan['user']) ?></code>.</p>
<?php if($maCanApply): ?><form method="post" action="/sites?tab=sqlite">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="mariadb.tenant"><input type="hidden" name="action" value="mariadb-tenant-apply">
<input type="hidden" name="plan_job" value="<?= html($maJob) ?>"><input type="hidden" name="plan_proof" value="<?= html($maProof) ?>"><input type="hidden" name="approval" value="<?= html($maPlan['approval']) ?>">
<label><input type="checkbox" required name="snapshot" value="yes"> Possuo snapshot de recuperação.</label>
<label><input type="checkbox" required name="confirm" value="yes"> Confirmo criar somente este banco persistente e sua conta isolada.</label>
<button>Criar banco MariaDB</button></form>
<?php else: ?><p>Conclua a revisão administrativa antes de confirmar.</p><?php endif ?><?php endif ?>
<?php if($maEligible): ?><form method="post" action="/sites?tab=sqlite"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="mariadb.tenant"><input type="hidden" name="action" value="mariadb-tenant-plan">
<label>Site <select name="slug" required><?php foreach($maEligible as $s): ?><option value="<?= html($s['slug']) ?>"><?= html($s['primary_domain']) ?></option><?php endforeach ?></select></label><button>Verificar plano de banco (somente leitura)</button></form><?php endif ?>
<?php endif ?></article><?php endif ?>

<?php elseif($tab==='sftp'): ?>
<article id="sftp" data-live-panel="sftp"><h2>Acesso SFTP aos sites</h2>
<p class="muted">Cada conta tem acesso apenas à pasta pública do próprio site, sem terminal SSH. Use SFTP (SSH File Transfer Protocol), não FTP sem criptografia.</p>
<p><strong>Dados de conexão:</strong> <span class="badge reserved">Somente local na VPS</span><br>Protocolo: <strong>SFTP</strong> · Servidor: <code>127.0.0.1</code> · Porta: <code>2222</code> · Pasta: <code>/public</code></p>
<p class="muted" id="sftp-local-notice">O endereço completo local é <code>127.0.0.1:2222</code>. O link local usa o endereço da própria VPS. Ainda não funciona no FileZilla ou WinSCP de outro computador; o acesso externo depende de liberação específica.</p>
<?php
$sftpState=null;$sftpBusy=false;
if(isset($_GET['sftp_job'])||isset($_GET['sftp_proof'])) {
    try {
        $sftpState=\VpsControl\SiteDataJobs::sftpStatus($_GET['sftp_job']??null,$_GET['sftp_proof']??null,$session);
        $sftpBusy=in_array($sftpState,['queued','running'],true);
        echo '<p role="status">'.html(['queued'=>'Na fila','running'=>'Em execução','done'=>'Concluído','failed'=>'Falha','review'=>'Revisão necessária','unknown'=>'Resultado indisponível'][$sftpState]).'</p>';
    } catch(Throwable) {echo '<p role="status">Consulta indisponível.</p>';}
}
$sftpSites=array_filter($sites,static fn($site)=>in_array($site['state'],['reserved','active'],true));
$sftpInfo=\VpsControl\SiteDataJobs::sftpInfo($sftpSites);
?>
<span hidden data-live-pending="<?= $sftpBusy?'1':'0' ?>"></span>
<p class="muted" data-live-notice aria-live="polite">O status é atualizado automaticamente.</p>
<?php if(!$sftpSites): ?><p>Crie um domínio ou subdomínio primeiro.</p>
<?php elseif($sftpInfo===null): ?><p role="status">SFTP indisponível: serviço ainda não homologado ou exige revisão.</p>
<?php if(!$sftpBusy): ?><details><summary>Verificar e recuperar primeira tentativa de senha</summary>
<p>Se a primeira configuração por senha falhou, o painel poderá retirar somente o acesso incompleto comprovado. Não toca nos arquivos ou nas contas de outros sites. Depois configure a senha novamente.</p>
<form method="post" action="/sites?tab=sftp"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="sftp.submit"><input type="hidden" name="action" value="recover-first"><input type="hidden" name="confirm" value="yes">
<label>Site <select name="slug" required><?php foreach($sftpSites as $s): ?><option value="<?= html($s['slug']) ?>"><?= html($s['primary_domain']) ?></option><?php endforeach ?></select></label>
<label>Digite o domínio exato <input name="domain_confirm" required maxlength="253" autocomplete="off" spellcheck="false"></label><button>Verificar e recuperar</button></form></details><?php endif ?>
<?php else: ?>
<div class="table-wrap"><table><thead><tr><th>Site</th><th>Usuário</th><th>Autenticação</th><th>Ações</th></tr></thead><tbody>
<?php foreach($sftpSites as $s): $entry=$sftpInfo['records'][$s['slug']]??null;$registered=$entry!==null;$passwordMode=($entry['method']??null)==='password';$passwordAvailable=$sftpInfo['password_available'];$sftpConnection=\VpsControl\SiteDataJobs::sftpConnection($s['slug'],$entry); ?>
<tr><td><?= html($s['primary_domain']) ?></td><td><code><?= html($sftpConnection['login']??'Definido ao cadastrar') ?></code><br><small>/public</small>
<?php if($sftpConnection!==null&&!$sftpBusy): ?><br><small>Link local (VPS): <a href="<?= html($sftpConnection['url']) ?>" rel="noreferrer" aria-describedby="sftp-local-notice"><code><?= html($sftpConnection['url']) ?></code></a></small><?php endif ?></td>
<td><span class="badge <?= $registered?'active':'reserved' ?>"><?= $registered?($passwordMode?'Senha configurada':'Chave cadastrada'):'Sem acesso' ?></span><?php if($registered&&!$passwordMode): ?><br><small><?= html($entry['fingerprint']) ?></small><?php endif ?></td>
<td><?php if(!$sftpBusy): ?>
<details><summary><?= $passwordMode?'Trocar para chave':($registered?'Trocar chave':'Cadastrar chave') ?></summary>
<form method="post" action="/sites?tab=sftp"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="sftp.submit"><input type="hidden" name="action" value="grant"><input type="hidden" name="slug" value="<?= html($s['slug']) ?>">
<label>Chave pública Ed25519 <textarea name="public_key" required maxlength="500" rows="3" spellcheck="false" autocomplete="off" placeholder="ssh-ed25519 AAAA..."></textarea></label>
<p class="muted">Cole somente a chave pública. Nunca envie sua chave privada. O modo chave substitui o acesso anterior. O usuário confirmado aparece na tabela após o cadastro; o login pode ser simplificado para o nome do site. A operação aguarda o encerramento de sessões ativas.</p>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo o acesso SFTP a <?= html($s['primary_domain']) ?>.</label>
<button><?= $registered?'Trocar chave':'Cadastrar chave' ?></button></form></details>
<?php if($passwordAvailable): ?><details><summary><?= $passwordMode?'Alterar senha':($registered?'Trocar para senha':'Cadastrar senha') ?></summary>
<form method="post" action="/sites?tab=sftp"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="sftp.submit"><input type="hidden" name="action" value="grant-password"><input type="hidden" name="slug" value="<?= html($s['slug']) ?>">
<label>Senha SFTP exclusiva <input type="password" name="sftp_password" required minlength="10" maxlength="64" autocomplete="new-password"></label>
<label>Confirme a senha <input type="password" name="sftp_password_confirm" required minlength="10" maxlength="64" autocomplete="new-password"></label>
<p class="muted">Use pelo menos 10 caracteres (até 64 bytes), preferencialmente uma senha aleatória e exclusiva. A senha não será exibida nem recuperada. Este modo substitui a chave anterior; não altera a senha do Linux ou do painel. O usuário confirmado aparece na tabela após o cadastro.</p>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo o acesso SFTP por senha a <?= html($s['primary_domain']) ?>.</label>
<button>Salvar senha SFTP</button></form></details>
<?php else: ?><small>Senha disponível após homologação. <a href="/admin?componentes=1#componentes">Configurar SFTP por senha</a>.</small><?php endif ?>
<?php if($registered&&isset($entry['login'])): ?><details><summary>Banco e logs privados</summary>
<p class="muted">Aplicação PHP: use <code>../data/</code> para o SQLite e <code>../log/application.log</code> para registros, fora de <code>/public</code>. O PHP também pode registrar erros em <code>../log/php-error.log</code> quando os logs privados estiverem habilitados. Para Python, use a área de dados configurada e os diagnósticos coletados pelo serviço.</p>
<p>O botão prepara as pastas ausentes e gera cópias somente para consulta/download em <code>/private/data</code> e <code>/private/logs</code> no SFTP. Não modifica o banco ativo nem libera a escrita via SFTP. São cópias atualizadas sob demanda, não arquivos ao vivo. Use nomes simples de SQLite (.sqlite3, .sqlite ou .db), com permissão 0600; os logs são os últimos 64 KiB por arquivo.</p>
<?php if(isset($entry['private_export'])): $export=$entry['private_export']; ?><p role="status">Cópia pronta: <?= (int)$export['files'] ?> arquivo(s), <?= html(date('d/m/Y H:i:s',(int)$export['created_at'])) ?>.</p><?php else: ?><p role="status">Nenhuma cópia preparada.</p><?php endif ?>
<form method="post" action="/sites?tab=sftp"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="sftp.submit"><input type="hidden" name="action" value="private-refresh"><input type="hidden" name="slug" value="<?= html($s['slug']) ?>">
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo preparar e atualizar as cópias privadas de <?= html($s['primary_domain']) ?> para este acesso SFTP.</label><button>Preparar / atualizar cópias</button></form>
<?php if(isset($entry['private_export'])): ?><form method="post" action="/sites?tab=sftp"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="sftp.submit"><input type="hidden" name="action" value="private-clear"><input type="hidden" name="slug" value="<?= html($s['slug']) ?>">
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo retirar somente as cópias para download; os bancos e logs originais serão preservados.</label><button>Retirar cópias</button></form><?php endif ?></details><?php endif ?>
<?php if($registered): ?><details><summary>Revogar acesso</summary>
<form method="post" action="/sites?tab=sftp"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="sftp.submit"><input type="hidden" name="action" value="revoke"><input type="hidden" name="slug" value="<?= html($s['slug']) ?>">
<p>Remove apenas o acesso SFTP. Os arquivos do site são preservados.</p>
<label>Confirme o domínio <?= html($s['primary_domain']) ?> <input name="domain_confirm" required maxlength="253" autocomplete="off" spellcheck="false"></label>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo a revogação deste acesso.</label>
<button>Revogar acesso</button></form></details><?php endif ?>
<?php else: ?><small>Aguarde a operação atual.</small><?php endif ?></td></tr>
<?php endforeach ?></tbody></table></div>
<?php endif ?></article>
<?php elseif($tab==='python'): ?>
<article id="python" data-live-panel="python"><h2>Aplicações Python</h2>
<p class="muted">A publicação de aplicações será preparada automaticamente ao escolher Python no cadastro, respeitando o isolamento e a memória disponível.</p>
<?php
$version=\VpsControl\PanelDatabase::version($database);$schemaResult=null;$schemaBusy=false;
if(isset($_GET['schema_job'])||isset($_GET['schema_proof'])) {
    try {
        $schemaResult=\VpsControl\SiteDataJobs::schemaStatus($_GET['schema_job']??null,$_GET['schema_proof']??null,$session);
        $schemaBusy=in_array($schemaResult['status'],['queued','running'],true);
        echo '<p role="status">'.html(['queued'=>'Na fila','running'=>'Em execução','done'=>'Concluído','failed'=>'Falha','review'=>'Revisão necessária','unknown'=>'Resultado indisponível'][$schemaResult['status']]).'</p>';
    } catch(Throwable) {echo '<p role="status">Consulta indisponível.</p>';}
}
?>
<?php $deployBusy=false;
if (isset($_GET['deploy_job'])) {
    try {$deploy=\VpsControl\SiteDataJobs::pythonDeploymentStatus($_GET['deploy_job'],$_GET['deploy_proof']??null,$session);$deployBusy=in_array($deploy['status'],['queued','running'],true);
        $labels=['queued'=>'Publicação na fila','running'=>'Publicação em execução','done'=>'Aplicação publicada e HTTPS verificado','failed'=>'Falha no candidato; código anterior restaurado e verificado','review'=>'Revisão necessária; não repita','unknown'=>'Resultado indisponível'];
        $text=$labels[$deploy['status']];
        if ($deploy['result']==='window') $text='A atualização automática está próxima. Aguarde e confirme novamente.';
        elseif ($deploy['result']==='busy') $text='Outra operação está na fila. Aguarde antes de publicar.';
        echo '<p role="status">'.html($text).'</p>';
    } catch(Throwable) {echo '<p role="status">Consulta indisponível.</p>';}
}
?>
<span hidden data-live-pending="<?= $schemaBusy||$deployBusy?'1':'0' ?>"></span>
<?php if($version===5): ?>
<h3>Preparar o inventário para Python</h3><p>Uma migração independente do atualizador preservará todos os domínios e sites PHP. O servidor fará um backup privado antes de modificar o banco. Não prossiga durante operações de publicação ou atualização.</p>
<?php if(!$schemaBusy): ?>
<form method="post" action="/sites?tab=python"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="python.schema"><input type="hidden" name="action" value="schema-plan"><button>Verificar plano de migração</button></form>
<?php if(is_array($schemaResult['plan']??null)): $plan=$schemaResult['plan']; ?>
<p>Inventário: <?= html((string)$plan['sites']) ?> sites, <?= html((string)$plan['domains']) ?> endereços. Builds compatíveis: <?= html((string)$plan['active_build']) ?> e <?= html((string)$plan['rollback_build']) ?>. A migração adiciona somente o tipo de execução; os sites existentes permanecem PHP.</p>
<form method="post" action="/sites?tab=python"><input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="python.schema"><input type="hidden" name="action" value="schema-apply">
<input type="hidden" name="selection_job" value="<?= html($_GET['schema_job']) ?>"><input type="hidden" name="selection_proof" value="<?= html($_GET['schema_proof']) ?>"><input type="hidden" name="approval" value="<?= html($plan['approval']) ?>">
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo a migração do inventário de sites com backup privado.</label>
<button>Confirmar migração</button></form>
<?php endif; endif; elseif($version===6): ?><p><span class="badge active">Inventário preparado</span> Os sites PHP permanecem inalterados.</p>
<?php if($pythonReady): ?><p><span class="badge active">Runtime homologado</span> Crie um domínio ou subdomínio em <a href="/sites?tab=sites">Sites</a> escolhendo WSGI ou ASGI. A aplicação inicial isolada e o HTTPS serão preparados automaticamente, conforme capacidade e DNS.</p><p class="muted">Publicação em código Python pequeno, com prova HTTPS e rollback de código. ZIP maior e dependências adicionais ainda estão em preparação.</p>
<?php $eligible=array_values(array_filter($sites,static fn($s)=>$s['state']==='active'&&(int)$s['local_only']===0&&in_array($s['runtime'],['python-wsgi','python-asgi'],true)&&($tlsStatus[$s['slug']]['expires_at']??0)>time())); ?>
<?php if(!$deployBusy&&$eligible): ?>
<h3>Publicar aplicação Python própria</h3>
<form method="post" enctype="multipart/form-data" action="/sites?tab=python" autocomplete="off">
<input type="hidden" name="csrf" value="<?= $token ?>"><input type="hidden" name="operation" value="python.deploy">
<label>Site Python <select name="slug" required><?php foreach($eligible as $site): ?><option value="<?= html($site['slug']) ?>"><?= html($site['primary_domain']) ?> (<?= html($site['runtime']) ?>)</option><?php endforeach ?></select></label>
<label>Código da aplicação (UTF-8, até 2 KiB) <textarea name="source" required maxlength="2048" rows="10" spellcheck="false" placeholder="def app(environ, start_response): ..."></textarea></label>
<p class="muted">Exporte a função ou objeto app conforme WSGI/ASGI. A rota / deve responder HTTP 200. Não inclua senhas, tokens ou chaves. Use VPS_SITE_DATA para dados persistentes. O rollback restaura o código, não alterações de dados que a aplicação fizer.</p>
<label><input type="checkbox" name="snapshot" value="yes" required> Possuo snapshot de recuperação do servidor.</label>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo publicar este código no site selecionado.</label>
<button>Publicar código Python</button></form>
<?php elseif(!$eligible): ?><p>Publique primeiro um site Python com certificado HTTPS válido.</p><?php endif ?>
<?php else: ?><p>Prepare os pacotes e finalize o ensaio local em <a href="/admin?componentes=1#componentes">Componentes</a> para liberar o cadastro Python.</p><?php endif ?>
<?php else: ?><p>Inventário exige revisão.</p><?php endif ?>
</article>
<?php endif ?>
<footer><?= $release ?></footer></main>
<?php if(in_array($tab,['sites','updates','files','sqlite','sftp','python','backups'],true)): ?><script nonce="<?= $nonce ?>"><?php readfile(__DIR__.'/site_status_poll.js'); ?></script><?php endif ?>
</body></html>
