<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap as Admin;
use VpsControl\PanelDatabase;
use VpsControl\SiteInventory;

require_once __DIR__ . '/../../src/app/AdministratorBootstrap.php';
require_once __DIR__ . '/../../src/app/SiteInventory.php';
require_once __DIR__ . '/../../src/routes/auth.php';
require_once __DIR__ . '/../../src/app/DisplayTime.php';
require_once __DIR__ . '/../../src/app/ComponentJobs.php';


function ensure(bool $ok, string $message): void
{
    if (!$ok) {
        throw new RuntimeException($message);
    }
}

ensure(\VpsControl\DisplayTime::format('Y-m-d H:i', strtotime('2026-12-29T17:03:00Z'))==='2026-12-29 14:03','Fuso de Brasilia invalido.');
$bases=SiteInventory::subdomainBases([['zone_name'=>'cdns.dev.br','mode'=>'zone'],['zone_name'=>'other.test','mode'=>'zone'],
    ['zone_name'=>'example.com','mode'=>'allowlist'],['zone_name'=>'cdns.dev.br','mode'=>'zone']]);
ensure($bases===['cdns.dev.br']&&SiteInventory::subdomain(' Loja-2 ','cdns.dev.br',$bases)==='loja-2.cdns.dev.br','Prefixo de subdominio invalido.');
foreach ([['loja.outro','cdns.dev.br'],['-loja','cdns.dev.br'],['loja','example.com'],['loja','CDNS.DEV.BR']] as [$prefix,$base]) {
    try {SiteInventory::subdomain($prefix,$base,$bases);throw new RuntimeException('Zona ou prefixo indevido aceito.');}catch(DomainException){}
}
$dependencyPlan=['component'=>'python','upgrades'=>[['name'=>'python3.13','from'=>'3.13.5-2','to'=>'3.13.5-2+deb13u5']],
    'installations'=>[['name'=>'gunicorn','to'=>'23.0.0-1']],'active_build'=>197,'rollback_build'=>196,'approval'=>str_repeat('a',64)];
ensure(\VpsControl\ComponentJobs::validPlan($dependencyPlan),'Plano de dependencias invalido.');
ensure(!\VpsControl\ComponentJobs::validPlan($dependencyPlan+['ssh'=>'private']),'Plano aceitou metadados privados.');
ensure(!\VpsControl\ComponentJobs::validPlan(array_replace($dependencyPlan,['rollback_build'=>195])),'Rollback sem suporte aceito.');
try {\VpsControl\ComponentJobs::maintenanceApply($dependencyPlan,str_repeat('b',64),'yes');throw new RuntimeException('Aprovacao divergente aceito.');}catch(DomainException){}
try {\VpsControl\ComponentJobs::maintenanceApply($dependencyPlan,$dependencyPlan['approval'],'no');throw new RuntimeException('Snapshot ausente aceito.');}catch(DomainException){}
try {\VpsControl\ComponentJobs::sftpSmoke('yes','no');throw new RuntimeException('Ensaio SFTP sem confirmacao aceito.');}catch(DomainException){}
try {\VpsControl\ComponentJobs::pythonSmoke('no','yes');throw new RuntimeException('Ensaio Python sem snapshot aceito.');}catch(DomainException){}
$reviewPlan=['blocked'=>true,'safe'=>true,'cause'=>'before-mutation','approval'=>str_repeat('a',64)];
ensure(\VpsControl\ComponentJobs::validReview($reviewPlan),'Plano de revisao invalido.');
ensure(!\VpsControl\ComponentJobs::validReview(array_replace($reviewPlan,['cause'=>'apt-review'])),'Revisao parcial aceita.');
ensure(\VpsControl\ComponentJobs::validReviewFailure('stale-plan')&&!\VpsControl\ComponentJobs::validReviewFailure('raw private output'),'Motivo de revisao nao controlado.');
try {\VpsControl\ComponentJobs::reviewApply($reviewPlan,str_repeat('b',64),'yes');throw new RuntimeException('Liberacao sem plano exato aceita.');}catch(DomainException){}

function dashboardContent(string $range): void
{
    echo '<p>sample ' . html($range) . '</p>';
}

umask(0077);
$directory = realpath(sys_get_temp_dir()) . DIRECTORY_SEPARATOR . 'vps-sites-' . bin2hex(random_bytes(8));
ensure(mkdir($directory, 0700), 'Diretório temporário indisponível.');
try {
    $path = $directory . DIRECTORY_SEPARATOR . 'panel.sqlite3';
    Admin::create($path, 'admin-test', Admin::passwordHash('synthetic password for site inventory'));
    $db = PanelDatabase::open($path);
    PanelDatabase::migrateSessions($db);
    PanelDatabase::migrateMfa($db);
    PanelDatabase::migrateAuthSecurity($db);
    ensure(PanelDatabase::version($db) === 4, 'Esquema anterior inesperado.');
    PanelDatabase::migrateSites($db);
    PanelDatabase::migrateSites($db);
    ensure(PanelDatabase::version($db) === 5, 'Migração não idempotente.');
    $first = SiteInventory::register($db, 'fase4a', 'fase4a.test', true, 1, time());
    $second = SiteInventory::register($db, 'fase4b', 'fase4b.test', true, 1, time());
    ensure($first !== $second && count(SiteInventory::list($db)) === 2, 'Inventário perdeu site.');
    SiteInventory::addDomain($db, $first, 'www.fase4a.test', time());
    foreach ([
        ['fase4a', 'outro.test'], ['outro', 'fase4a.test'], ['../fora', 'fora.test'],
        ['terceiro', 'fora.local'], ['terceiro', '127.0.0.1'],
    ] as [$slug, $domain]) {
        try {
            SiteInventory::register($db, $slug, $domain, true, 1, time());
            throw new RuntimeException('Entrada inválida ou duplicada aceita.');
        } catch (DomainException|PDOException) {
            // Validation and uniqueness are both enforced.
        }
    }
    ensure(count(SiteInventory::list($db)) === 2 &&
        (int) $db->query('SELECT COUNT(*) FROM site_domains')->fetchColumn() === 3 &&
        $db->query('PRAGMA integrity_check')->fetchColumn() === 'ok', 'Transação parcial ou SQLite inválido.');
    require_once __DIR__ . '/../../src/app/SiteDataJobs.php';
    $backupPlan=['site'=>'fase4a','operation'=>'backup','admitted_bytes'=>8388608,'approval'=>str_repeat('a',64),'fingerprint'=>str_repeat('b',64)];
    ensure(\VpsControl\SiteDataJobs::validSiteBackupPlan($backupPlan),'Plano de backup válido recusado.');
    $activeBackupPlan=array_replace($backupPlan,['operation'=>'active-backup']);
    ensure(\VpsControl\SiteDataJobs::validSiteBackupPlan($activeBackupPlan)
        &&!\VpsControl\SiteDataJobs::validSiteBackupPlan($activeBackupPlan+['path'=>'/srv'])
        &&!\VpsControl\SiteDataJobs::validSiteBackupPlan(array_replace($activeBackupPlan,['admitted_bytes'=>0])),
        'Plano de backup ativo divergente.');
    try {\VpsControl\SiteDataJobs::siteBackupApplyParams($db,$activeBackupPlan,$activeBackupPlan['approval'],'yes','yes');throw new RuntimeException('Pausa de site sem confirmação explícita aceita.');}catch(DomainException){}

    $restorePlan=array_replace($backupPlan,['operation'=>'restore','admitted_bytes'=>0])+['archive_id'=>str_repeat('b',64)];
    ensure(\VpsControl\SiteDataJobs::validSiteBackupPlan($restorePlan),'Plano de restauração válido recusado.');
    ensure(!\VpsControl\SiteDataJobs::validSiteBackupPlan(array_diff_key($restorePlan,['archive_id'=>true]))
        &&!\VpsControl\SiteDataJobs::validSiteBackupPlan(array_replace($restorePlan,['archive_id'=>'../archive'])),
        'Arquivo de restauração inseguro aceito.');
    try {\VpsControl\SiteDataJobs::siteBackupApplyParams($db,$restorePlan,$restorePlan['approval'],'yes','yes');throw new RuntimeException('Restauração sem confirmação explícita aceita.');}catch(DomainException){}

    ensure(!\VpsControl\SiteDataJobs::validSiteBackupPlan($backupPlan+['path'=>'/tmp/other'])
        &&!\VpsControl\SiteDataJobs::validSiteBackupPlan(array_replace($backupPlan,['admitted_bytes'=>67108864]))
        &&!\VpsControl\SiteDataJobs::validSiteBackupPlan(array_replace($backupPlan,['operation'=>'key'])),
        'Plano de backup inválido aceito.');
    ensure(\VpsControl\SiteDataJobs::validSiteBackupPlan(array_replace($backupPlan,['operation'=>'initialize','admitted_bytes'=>0])),'Plano de preparo inválido.');
    try {\VpsControl\SiteDataJobs::siteBackupApplyParams($db,$backupPlan,str_repeat('c',64),'yes','yes');throw new RuntimeException('Aprovação divergente aceita.');}catch(DomainException){}
    try {\VpsControl\SiteDataJobs::siteBackupStatus('a4a39913-5ffa-47e7-936e-dc1577b9b14f','invalid',['csrf_token'=>'synthetic']);throw new RuntimeException('Consulta sem prova aceita.');}catch(DomainException){}
    $inventoryCheck=new ReflectionMethod(\VpsControl\SiteDataJobs::class,'validSiteBackupInventory');
    $backupList=['site'=>'fase4a','offset'=>60,'next'=>null,'verified_content'=>false,'archives'=>[
        ['archive_id'=>str_repeat('c',64),'files'=>1,'bytes'=>4,'encrypted_bytes'=>16,'recorded_at'=>1]]];
    ensure($inventoryCheck->invoke(null,$backupList),'Recibo anterior válido recusado.');
    ensure($inventoryCheck->invoke(null,$backupList+['history_remaining'=>0]),'Última página com histórico cheio recusada.');
    foreach([-1,65,true,'0'] as $badSlots)ensure(!$inventoryCheck->invoke(null,$backupList+['history_remaining'=>$badSlots]),'Vagas inválidas aceitas.');
    $testKey=openssl_pkey_new(['private_key_bits'=>3072,'private_key_type'=>OPENSSL_KEYTYPE_RSA]);
    ensure($testKey!==false,'Chave sintetica indisponivel.');
    $testPublic=openssl_pkey_get_details($testKey)['key'];
    $envelope=\VpsControl\SiteDataJobs::encryptCloudflareToken('synthetic_token_000000',$testPublic);
    ensure(strlen($envelope)===512 && openssl_private_decrypt(base64_decode($envelope,true),$decoded,$testKey,OPENSSL_PKCS1_OAEP_PADDING)
        && $decoded==='synthetic_token_000000','Envelope Cloudflare nao interopera.');
    $zoneEnvelope=\VpsControl\SiteDataJobs::zoneEnvelope('example.net',str_repeat('a',32),'synthetic_token_000000',$testPublic);
    ensure(array_keys($zoneEnvelope)===['action','zone_name','zone_id','ciphertext']&&$zoneEnvelope['action']==='dns-zone-configure'
        &&strlen($zoneEnvelope['ciphertext'])===512,'Contrato cifrado de zona inválido.');
    ensure(\VpsControl\SiteDataJobs::zoneParams(['action'=>'dns-zone-enable'])===['action'=>'dns-zone-enable'],'Autorização de zona legada inválida.');
    try { \VpsControl\SiteDataJobs::encryptCloudflareToken('short',$testPublic);throw new RuntimeException('Token invalido aceito.'); }
    catch (DomainException) {}
    $qa=\VpsControl\SiteDataJobs::qaEnvelope('github_pat_'.str_repeat('A',50),$testPublic);
    ensure($qa['action']==='configure'&&strlen($qa['ciphertext'])===512,'Envelope QA inválido.');
    $sha=str_repeat('a',40);
    ensure(adminSection([])==='admin'&&adminSection(['section'=>'components'])==='components','Navegação admin divergente.');
    ensure(adminSection(['maintenance_job'=>'synthetic'])==='components'&&adminSection(['backup_job'=>'synthetic'])==='backups'&&adminSection(['timezone_job'=>'synthetic'])==='settings','Redirecionamento de status divergente.');
    ensure(adminSection(['section'=>'../../etc'])==='admin','Seção arbitrária aceita.');
    ensure(adminSection(['maria_job'=>'x'])==='components'&&adminSection(['componentes'=>'1'])==='components'&&adminSection(['firewall'=>'1'])==='security','Rota legada perdida.');
    ensure(str_contains(panelBrand(),'data:image/webp;base64,')&&str_contains(panelBrand(),'alt="CDNS"'),'Logo CDNS ausente.');
    ensure(\VpsControl\SiteDataJobs::validSiteBackupReadiness(['status'=>'review','reason'=>'partial-setup']),'Diagnóstico backup válido recusado.');
    ensure(!\VpsControl\SiteDataJobs::validSiteBackupReadiness(['status'=>'prepared','reason'=>'partial-setup']),'Estado impossível liberado.');
    ensure(!\VpsControl\SiteDataJobs::validSiteBackupReadiness(['status'=>'review','reason'=>'/secret']),'Diagnóstico backup expõe caminho.');
    ensure(!\VpsControl\SiteDataJobs::validSiteBackupReadiness(['status'=>'prepared','reason'=>'ready','key'=>'segredo']),'Diagnóstico backup expõe chave.');
    $bk=['status'=>'recent','timer_ready'=>true,'count'=>2,'latest_at'=>1000,'latest_bytes'=>10,'last_service_at'=>1010];
    ensure(\VpsControl\SiteDataJobs::validBackupStatus($bk),'Backup status inválido.');
    ensure(!\VpsControl\SiteDataJobs::validBackupStatus(array_replace($bk,['key'=>'unexpected'])),'Status backup expõe chave.');
    ensure(!\VpsControl\SiteDataJobs::validBackupStatus(array_replace($bk,['count'=>8])),'Retenção fora do limite.');
    ensure(!\VpsControl\SiteDataJobs::validBackupStatus(['status'=>'archive-unknown-entry-recent','timer_ready'=>true,'count'=>0,'latest_at'=>null,'latest_bytes'=>null,'last_service_at'=>null]),'Prova parcial sem cópia correlacionada aceita.');
    foreach(['archive-directory','archive-intermediate','archive-unknown-entry','archive-metadata','archive-time','archive-retention'] as $reason)ensure(\VpsControl\SiteDataJobs::validBackupStatus(['status'=>$reason,'timer_ready'=>true,'count'=>0,'latest_at'=>null,'latest_bytes'=>null,'last_service_at'=>null]),'Categoria fixa de inventário inválida.');
    $tz=['current'=>'Etc/UTC','desired'=>'America/Sao_Paulo','ready'=>false,'approval'=>str_repeat('a',64)];
    ensure(\VpsControl\SiteDataJobs::validTimezonePlan($tz),'Plano de fuso rejeitado.');
    ensure(\VpsControl\SiteDataJobs::timezoneApplyParams($tz,$tz['approval'],'yes','yes')===['action'=>'timezone-apply','approval'=>$tz['approval'],'snapshot'=>true],'Pedido de fuso incorreto.');
    ensure(!\VpsControl\SiteDataJobs::validTimezonePlan(array_replace($tz,['current'=>'../etc'])),'Fuso inseguro.');
    try {\VpsControl\SiteDataJobs::timezoneApplyParams($tz,$tz['approval'],'no','yes');throw new RuntimeException('Snapshot ausente aceito.');}catch(DomainException){}
    $pythonSite=['state'=>'active','runtime'=>'python-wsgi','local_only'=>0,'slug'=>'sample','fingerprint'=>str_repeat('a',64)];
    $pythonPost=['source'=>'app = None','snapshot'=>'yes','confirm'=>'yes'];
    $pyRequest=\VpsControl\SiteDataJobs::pythonSourceParams($pythonSite,$pythonPost);
    ensure($pyRequest['action']==='python-deploy'&&$pyRequest['source']===base64_encode($pythonPost['source'])&&$pyRequest['source_sha']===hash('sha256',$pythonPost['source']),'Código Python divergente.');
    try {\VpsControl\SiteDataJobs::pythonSourceParams(array_replace($pythonSite,['runtime'=>'php']),$pythonPost);throw new RuntimeException('Deploy Python em PHP aceito.');}catch(DomainException){}
    try {\VpsControl\SiteDataJobs::pythonSourceParams($pythonSite,array_replace($pythonPost,['snapshot'=>'no']));throw new RuntimeException('Snapshot ausente aceito.');}catch(DomainException){}
    ensure(\VpsControl\SiteDataJobs::qaScheduleParams(['mode'=>'daily','time'=>'23:30','confirm'=>'yes'])===['action'=>'auto-schedule','mode'=>'daily','time'=>'23:30'],'Horario diario invalido.');
    ensure(\VpsControl\SiteDataJobs::qaScheduleParams(['mode'=>'interval','time'=>'23:30','confirm'=>'yes'])===['action'=>'auto-schedule','mode'=>'interval','time'=>null],'Intervalo invalido.');
    try {\VpsControl\SiteDataJobs::qaScheduleParams(['mode'=>'daily','time'=>'24:30','confirm'=>'yes']);throw new RuntimeException('Hora invalida aceita.');}catch(DomainException){}
    ensure(\VpsControl\SiteDataJobs::qaDeployParams(['sha'=>$sha,'sha_confirm'=>$sha,'confirm'=>'yes'])===['action'=>'deploy','sha'=>$sha],'Revisão QA inválida.');
    try {\VpsControl\SiteDataJobs::qaDeployParams(['sha'=>$sha,'sha_confirm'=>str_repeat('b',40),'confirm'=>'yes']);throw new RuntimeException('Revisão divergente aceita.');}catch(DomainException){}
    $job='4a1be4bf-8a33-4511-82fa-e9b6ce567193';
    $session=['csrf_token'=>'synthetic-csrf'];
    $synthetic=['id'=>1,'created_at'=>100,'slug'=>'sample','primary_domain'=>'sample.example.net','local_only'=>0];
    $expected='0fde535504477067730485198515d85dca8c0fb35e52214f4a46cbdc0a58be12';
    ensure(SiteInventory::publicationFingerprint($synthetic,['sample.example.net'])===$expected,'Fingerprint diverge do protocolo root.');
    ensure(SiteInventory::publicationFingerprint($synthetic+['runtime'=>'python-wsgi'],['sample.example.net'])==='94dc0d773c66d584a4731c01820d77d9f9b5a84c1bb92a9be94c62ae16c2fd53','Fingerprint Python WSGI divergente.');
    ensure(SiteInventory::publicationFingerprint($synthetic+['runtime'=>'python-asgi'],['sample.example.net'])==='8500f4967d427a7ee501226cf0a6508d87dd4632488bea96bdb36c4f206deabb','Fingerprint Python ASGI divergente.');
    ensure(SiteInventory::publicationFingerprint($synthetic,['alias.example.net','sample.example.net'])!==$expected,'Alias nao altera fingerprint.');
    $pub=\VpsControl\SiteDataJobs::publicationParams($db,'fase4a',true);
    ensure($pub['action']==='publish'&&$pub['retry']===false&&strlen($pub['fingerprint'])===64,'Publicacao inicial invalida.');
    $removal=\VpsControl\SiteDataJobs::removalParams($db,['slug'=>'fase4a','domain_confirm'=>'fase4a.test']);
    ensure($removal['action']==='remove'&&$removal['domain']==='fase4a.test'&&$removal['fingerprint']===$pub['fingerprint'],'Exclusao nao vinculada.');
    ensure(\VpsControl\SiteDataJobs::removalParams($db,['slug'=>'fase4a','domain_confirm'=>' HTTPS://FASE4A.TEST/ '])===$removal,'URL exata nao normalizada.');
    ensure(\VpsControl\SiteDataJobs::filePath('/srv/vps-control/sites/fase4a/public/pasta/index.php','fase4a')==='pasta/index.php','Raiz publica nao normalizada.');
    ensure(\VpsControl\SiteDataJobs::filePath('/srv/vps-control/sites/fase4a/public/','fase4a',true)==='','Listagem raiz invalida.');
    ensure(\VpsControl\SiteDataJobs::filePath('./pasta/index.php','fase4a')==='pasta/index.php','Caminho relativo invalido.');
    foreach (['/srv/vps-control/sites/fase4b/public/a.php','../segredo','/etc/passwd','/srv/vps-control/sites/fase4a/public/../data/x','/','index.php '] as $badPath) {
        try {\VpsControl\SiteDataJobs::filePath($badPath,'fase4a');throw new RuntimeException('Caminho externo aceito.');} catch(DomainException) {}
    }
    foreach (['outro.test','','https://fase4a.test/path','https://fase4a.test:8443/','https://fase4a.test.evil/'] as $invalid) {
        try { \VpsControl\SiteDataJobs::removalParams($db,['slug'=>'fase4a','domain_confirm'=>$invalid]);throw new RuntimeException('Dominio errado aceito.'); }
        catch (DomainException) {}
    }
    $status=['fingerprint'=>$expected,'job'=>$job,'stage'=>'dns','status'=>'running','updated_at'=>100];
    ensure(\VpsControl\SiteDataJobs::publicationEntry($status,$expected,150)!==null,'Status de publicacao invalido.');
    ensure(\VpsControl\SiteDataJobs::publicationEntry($status,'bad',150)===null,'Status de outro inventario aceito.');
    $capacity=$status; $capacity['stage']='http-capacity'; $capacity['status']='failed';
    ensure(\VpsControl\SiteDataJobs::publicationEntry($capacity,$expected,150)!==null,'Falha de capacidade invalida.');
    $runtime=$status; $runtime['stage']='runtime';
    ensure(\VpsControl\SiteDataJobs::publicationEntry($runtime,$expected,150)!==null,'Status Python invalido.');
    $runtime['stage']='runtime-capacity';
    ensure(\VpsControl\SiteDataJobs::publicationEntry($runtime,$expected,150)===null,'Capacidade Python em execucao aceita.');
    $runtime['status']='failed';
    ensure(\VpsControl\SiteDataJobs::publicationEntry($runtime,$expected,150)!==null,'Falha capacidade Python invalida.');
    $capacity['status']='running';
    ensure(\VpsControl\SiteDataJobs::publicationEntry($capacity,$expected,150)===null,'Capacidade em execucao aceita.');
    ensure(\VpsControl\SiteDataJobs::hostingParams($db,['slug'=>'fase4a','action'=>'reserve'])===['slug'=>'fase4a','action'=>'reserve'], 'Reserva não validada.');
    ensure(\VpsControl\SiteDataJobs::hostingProof($job,$session)!==\VpsControl\SiteDataJobs::proof($job,$session), 'Protocolo não separado.');
    foreach ([['slug'=>'fase4a','action'=>'activate'],['slug'=>'fase4a','action'=>'dns-create'],['slug'=>'../fora','action'=>'reserve'],['slug'=>'fase4a','action'=>'shell']] as $params) {
        try {
            \VpsControl\SiteDataJobs::hostingParams($db,$params);
            throw new RuntimeException('Operação de hospedagem inválida aceita.');
        } catch (DomainException) {}
    }
    ob_start();
    sitesPage($db, ['username' => 'admin-test', 'csrf_token' => 'synthetic-csrf']);
    $page = ob_get_clean();
    ensure(str_contains($page, 'aria-label="Menu principal"') &&
        str_contains($page, 'href="/admin"') && str_contains($page, 'href="/sites" aria-current="page"') &&
        str_contains($page, 'fase4a.test') && str_contains($page, 'hosting.submit') && str_contains($page,'Tentar novamente') && str_contains($page,'Excluir site') && str_contains($page,'domain_confirm') && !str_contains($page, 'Preparar e publicar'), 'Navegação ou inventário não renderizou.');
    ensure(SiteInventory::suggestSlug($db,'loja.exemplo.com.br',false)==='loja-exemplo-com-br','Nome interno não gerado.');
    ensure(strlen(SiteInventory::suggestSlug($db,'uma-loja-com-nome-muito-longo.example.com',false))<=20,'Nome longo não limitado.');
    ensure(preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',SiteInventory::suggestSlug($db,'12loja.exemplo.com.br',false))===1,'Nome numérico inválido.');
    ensure(str_contains($page,'Adicionar site')&&str_contains($page,'Domínio')&&str_contains($page,'Subdomínio')
        &&str_contains($page,'Opções avançadas')&&!str_contains($page,'name="code"')&&str_contains($page,'name="confirm"')&&!str_contains($page,'Ativar aplicação Python preparada'),'Tela principal não simplificada.');
    foreach(['domains'=>'Vincular outro endereço','files'=>'Arquivos','logs'=>'Logs privados do site','sqlite'=>'Bancos de dados SQLite','sftp'=>'Acesso SFTP aos sites','python'=>'Aplicações Python','cloudflare'=>'Integração Cloudflare','backups'=>'Backup criptografado do site'] as $tab=>$title) {
        $_GET['tab']=$tab;
        ob_start();
        sitesPage($db,['username'=>'admin-test','csrf_token'=>'synthetic-csrf']);
        $view=ob_get_clean();
        if ($tab==='backups') ensure(!str_contains($view,'value="backup-site-plan"')&&str_contains($view,'Serviço de backup indisponível')&&str_contains($view,'O agente não respondeu com um estado válido.'),'Backup ativo sem prova de prontidão.');
        if ($tab==='sftp') ensure(str_contains($view,'Somente local na VPS')&&str_contains($view,'Servidor: <code>127.0.0.1</code>')&&str_contains($view,'Porta: <code>2222</code>')&&!str_contains($view,'href="sftp://'),'Dados locais SFTP ausentes ou link sem conta.');
        if ($tab==='cloudflare') ensure(str_contains($view,'Adicionar zona')&&!str_contains($view,'Site autorizado'),'Zona deve ser independente do site.');
        ensure(str_contains($view,$title)&&str_contains($view,'tab='.$tab.'" aria-current="page"')
            &&!str_contains($view,'name="site_type"'),'Aba incorreta.');
    }
    unset($_GET['tab']);
    $db->exec("UPDATE sites SET state='reserved' WHERE slug='fase4a'");
    $local=\VpsControl\SiteDataJobs::sftpConnection('fase4a',['method'=>'password','login'=>'caetano']);
    ensure($local===['host'=>'127.0.0.1','port'=>2222,'login'=>'caetano','path'=>'/public','url'=>'sftp://caetano@127.0.0.1:2222','external'=>false],'URI SFTP local divergente.');
    ensure(\VpsControl\SiteDataJobs::sftpConnection('fase4a',['method'=>'key'])['url']==='sftp://vps-site-fase4a@127.0.0.1:2222','URI legada divergente.');
    foreach ([null,[],['method'=>'ftp','login'=>'caetano'],['method'=>'password','login'=>'root'],['method'=>'key','login'=>'evil@domain'],['method'=>'password','login'=>'vps-site-outro'],['method'=>'key','login'=>'"><script>']] as $bad) {
        ensure(\VpsControl\SiteDataJobs::sftpConnection('fase4a',$bad)===null,'URI SFTP insegura ou acesso inexistente.');
    }
    $key='ssh-ed25519 '.base64_encode(pack('N',11).'ssh-ed25519'.pack('N',32).str_repeat('a',32));
    ensure(\VpsControl\SiteDataJobs::sftpKey($key.' fixture')===$key,'Chave publica nao canonizada.');
    foreach ([$key."\n".$key,'ssh-rsa '.substr($key,12),'command="id" '.$key,'ssh-ed25519 AAAA',$key."\0"] as $invalidKey) {
        try {\VpsControl\SiteDataJobs::sftpKey($invalidKey);throw new RuntimeException('Chave insegura aceita.');}catch(DomainException){}
    }
    $db->exec("UPDATE sites SET state='active' WHERE slug='fase4a'");
    $enableLog=\VpsControl\SiteDataJobs::logEnableParams($db,['slug'=>'fase4a','confirm'=>'yes']);
    ensure($enableLog['action']==='logs-enable'&&$enableLog['slug']==='fase4a','Ativação de log sem inventário.');
    $profile=\VpsControl\SiteDataJobs::phpProfileParams($db,['slug'=>'fase4a','confirm'=>'yes','workers'=>'1']);
    ensure($profile['action']==='php-profile'&&$profile['slug']==='fase4a'&&$profile['workers']===1,'Perfil PHP sem inventário.');
    foreach (['0','3',1,true] as $invalidWorker) {
        try {\VpsControl\SiteDataJobs::phpProfileParams($db,['slug'=>'fase4a','confirm'=>'yes','workers'=>$invalidWorker]);throw new RuntimeException('Limite PHP inseguro aceito.');}catch(DomainException){}
    }
    try {\VpsControl\SiteDataJobs::phpProfileParams($db,['slug'=>'fase4a','confirm'=>'no','workers'=>'1']);throw new RuntimeException('Perfil PHP não confirmado.');}catch(DomainException){}
    try {\VpsControl\SiteDataJobs::logEnableParams($db,['slug'=>'fase4a','confirm'=>'no']);throw new RuntimeException('Ativação não confirmada.');}catch(DomainException){}
    $db->exec("UPDATE sites SET state='reserved' WHERE slug='fase4a'");
    foreach(['app','app.sqlite3','app.sqlite','app.db'] as $filename) {
        $query=\VpsControl\SiteDataJobs::fromPost($db,['kind'=>'sqlite','action'=>'tables','slug'=>'fase4a','name'=>$filename,'offset'=>'0']);
        ensure($query['name']===$filename&&\VpsControl\SiteDataJobs::readOnly($query),'Consulta SQLite válida recusada.');
    }
    foreach(['../app.db','app.db-wal','app.DB','path/app.sqlite'] as $badName) {
        try {\VpsControl\SiteDataJobs::fromPost($db,['kind'=>'sqlite','action'=>'tables','slug'=>'fase4a','name'=>$badName,'offset'=>'0']);throw new RuntimeException('Caminho SQLite inseguro aceito.');}catch(DomainException){}
    }
    try {\VpsControl\SiteDataJobs::fromPost($db,['kind'=>'sqlite','action'=>'create','slug'=>'fase4a','name'=>'app.db']);throw new RuntimeException('Mutação com extensão não homologada aceita.');}catch(DomainException){}
    $log=\VpsControl\SiteDataJobs::fromPost($db,['kind'=>'logs','action'=>'tail','slug'=>'fase4a','name'=>'php-error.log']);
    ensure($log===['kind'=>'logs','action'=>'tail','slug'=>'fase4a','name'=>'php-error.log']&&\VpsControl\SiteDataJobs::readOnly($log),'Log privado sem leitura restrita.');
    try {\VpsControl\SiteDataJobs::fromPost($db,['kind'=>'logs','action'=>'tail','slug'=>'fase4a','name'=>'../data']);throw new RuntimeException('Log arbitrario aceito.');}catch(DomainException){}
    $grant=\VpsControl\SiteDataJobs::sftpParams($db,['action'=>'grant','slug'=>'fase4a','confirm'=>'yes','public_key'=>$key.' fixture']);
    ensure($grant===['action'=>'grant','slug'=>'fase4a','fingerprint'=>$pub['fingerprint'],'key'=>$key],'Grant sem fingerprint correto.');
    foreach (['private-refresh','private-clear'] as $action) {
        $private=\VpsControl\SiteDataJobs::sftpParams($db,['action'=>$action,'slug'=>'fase4a','confirm'=>'yes']);
        ensure($private===['action'=>$action,'slug'=>'fase4a','fingerprint'=>$pub['fingerprint']],'Exportação privada sem identidade.');
        try {\VpsControl\SiteDataJobs::sftpParams($db,['action'=>$action,'slug'=>'fase4a','confirm'=>'no']);throw new RuntimeException('Exportação sem confirmação.');}catch(DomainException){}
    }
    $revoke=\VpsControl\SiteDataJobs::sftpParams($db,['action'=>'revoke','slug'=>'fase4a','confirm'=>'yes','domain_confirm'=>'fase4a.test']);
    ensure($revoke===['action'=>'revoke','slug'=>'fase4a','fingerprint'=>$pub['fingerprint']],'Revogacao SFTP invalida.');
    $recover=\VpsControl\SiteDataJobs::sftpParams($db,['action'=>'recover-first','slug'=>'fase4a','confirm'=>'yes','domain_confirm'=>'fase4a.test']);
    ensure($recover===['action'=>'recover-first','slug'=>'fase4a','fingerprint'=>$pub['fingerprint']],'Recuperacao SFTP invalida.');
    try {\VpsControl\SiteDataJobs::sftpParams($db,['action'=>'recover-first','slug'=>'fase4a','confirm'=>'yes','domain_confirm'=>'fase4b.test']);throw new RuntimeException('Recuperacao sem dominio exato.');}catch(DomainException){}

    foreach ([['action'=>'revoke','slug'=>'fase4a','confirm'=>'yes','domain_confirm'=>'fase4b.test'],
        ['action'=>'grant','slug'=>'fase4b','confirm'=>'yes','public_key'=>$key],
        ['action'=>'grant','slug'=>'fase4a','confirm'=>'no','public_key'=>$key]] as $invalidSftp) {
        try {\VpsControl\SiteDataJobs::sftpParams($db,$invalidSftp);throw new RuntimeException('SFTP incorreto aceito.');}catch(DomainException){}
    }
    ensure(\VpsControl\SiteDataJobs::sftpProof($job,$session)!==\VpsControl\SiteDataJobs::hostingProof($job,$session),'Provas SFTP nao separadas.');
    $schemaApproval=str_repeat('a',64);
    ensure(\VpsControl\SiteDataJobs::schemaApplyParams(['approval'=>$schemaApproval],$schemaApproval)===['action'=>'schema-apply','approval'=>$schemaApproval],'Plano schema nao vinculado.');
    try {\VpsControl\SiteDataJobs::schemaApplyParams(['approval'=>$schemaApproval],str_repeat('b',64));throw new RuntimeException('Plano incorreto aceito.');}catch(DomainException) {}
    ensure(\VpsControl\SiteDataJobs::schemaProof($job,$session)!==\VpsControl\SiteDataJobs::hostingProof($job,$session),'Prova schema nao separada.');

    $pair=openssl_pkey_new(['private_key_type'=>OPENSSL_KEYTYPE_RSA,'private_key_bits'=>3072]);
    ensure($pair!==false,'Chave descartavel RSA ausente.');
    $details=openssl_pkey_get_details($pair);
    $fixturePassword='fixture-password-unique-123';
    $cipher=\VpsControl\SiteDataJobs::sftpPasswordEnvelope($fixturePassword,$fixturePassword,'fase4a',$pub['fingerprint'],$details['key']);
    ensure(strlen($cipher)===512&&!str_contains($cipher,$fixturePassword),'Envelope SFTP invalido.');
    ensure(openssl_private_decrypt(base64_decode($cipher,true),$decoded,$pair,OPENSSL_PKCS1_OAEP_PADDING),'Envelope nao decifrado.');
    $decoded=json_decode($decoded,true,512,JSON_THROW_ON_ERROR);
    ensure($decoded['purpose']==='sftp-password-v1'&&$decoded['slug']==='fase4a'&&$decoded['fingerprint']===$pub['fingerprint']
           &&password_verify($fixturePassword,$decoded['hash'])&&!array_key_exists('password',$decoded),'Envelope sem vinculo ou hash incorreto.');
    \VpsControl\SiteDataJobs::validateSftpPassword('Aa1b2c3d4!','Aa1b2c3d4!');
    \VpsControl\SiteDataJobs::validateSftpPassword('áéíóúÁÉÍÓÚ','áéíóúÁÉÍÓÚ');
    foreach (['curta','Aa1b2c3d4', 'áéíóúÁÉÍÓ',str_repeat('a',65),"fixture-password\0invalid"] as $wrong) {
        try { \VpsControl\SiteDataJobs::validateSftpPassword($wrong,$wrong);throw new RuntimeException('Senha invalida aceita.'); } catch(DomainException) {}
    }
    try { \VpsControl\SiteDataJobs::validateSftpPassword($fixturePassword,'diferente');throw new RuntimeException('Confirmacao invalida aceita.'); } catch(DomainException) {}

    $_GET['tab']='sftp';ob_start();sitesPage($db,['username'=>'admin-test','csrf_token'=>'synthetic-csrf']);$sftpPage=ob_get_clean();unset($_GET['tab']);
    ensure(str_contains($sftpPage,'127.0.0.1:2222')&&str_contains($sftpPage,'data-live-panel="sftp"'),'SFTP QA sem estado/limite exibido.');

    try {
        \VpsControl\SiteDataJobs::hostingParams($db,['slug'=>'fase4a','action'=>'dns-create']);
        throw new RuntimeException('DNS Cloudflare aceitou site local.');
    } catch (DomainException) {}
    $public=SiteInventory::register($db, 'cloudflare-test', 'site.example.net', false, 1, time());
    $db->exec("UPDATE sites SET state='reserved' WHERE slug='cloudflare-test'");
    ensure(\VpsControl\SiteDataJobs::hostingParams($db,['slug'=>'cloudflare-test','action'=>'dns-create'])===
        ['slug'=>'cloudflare-test','action'=>'dns-create'], 'DNS Cloudflare nao validado.');
    ob_start();
    sitesPage($db,['username'=>'admin-test','csrf_token'=>'synthetic-csrf']);
    $cloudflarePage=ob_get_clean();
    ensure(str_contains($cloudflarePage,'name="action" value="publish"')
        &&!str_contains($cloudflarePage,'name="action" value="dns-create"')&&str_contains($cloudflarePage,'/srv/vps-control/sites/cloudflare-test/public'),'Publicacao automatica ou pasta ausente.');
    try {
        \VpsControl\SiteDataJobs::hostingParams($db,['slug'=>'cloudflare-test','action'=>'tls-enable']);
        throw new RuntimeException('TLS aceitou site reservado.');
    } catch (DomainException) {}
    $db->exec("UPDATE sites SET state='active' WHERE slug='cloudflare-test'");
    $rdParams=\VpsControl\SiteDataJobs::redisPlanParams($db,'cloudflare-test','activate');
    $rdPlan=['action'=>'activate','site'=>'cloudflare-test','fingerprint'=>$rdParams['fingerprint'],'memory_mib'=>64,'volatile'=>true,'approval'=>str_repeat('b',64)];
    ensure(\VpsControl\SiteDataJobs::validRedisPlan($rdPlan),'Plano Redis inválido.');
    ensure(\VpsControl\SiteDataJobs::redisApplyParams($db,$rdPlan,$rdPlan['approval'],'yes','yes')===array_replace($rdParams,['action'=>'redis-apply','approval'=>$rdPlan['approval'],'snapshot'=>true]),'Confirmação Redis divergente.');
    ensure(!\VpsControl\SiteDataJobs::validRedisPlan(array_replace($rdPlan,['volatile'=>false])),'Cache persistente aceito.');
    try {\VpsControl\SiteDataJobs::redisApplyParams($db,array_replace($rdPlan,['fingerprint'=>str_repeat('c',64)]),$rdPlan['approval'],'yes','yes');throw new RuntimeException('Fingerprint Redis alterado aceito.');}catch(DomainException){}
    try {\VpsControl\SiteDataJobs::redisApplyParams($db,$rdPlan,$rdPlan['approval'],'no','yes');throw new RuntimeException('Snapshot Redis ausente aceito.');}catch(DomainException){}

    $maParams=\VpsControl\SiteDataJobs::mariaTenantPlanParams($db,'cloudflare-test');
    $maPlan=['scope'=>'tenant','site'=>'cloudflare-test','fingerprint'=>$maParams['fingerprint'],
        'database'=>'vps-cloudflare-test','user'=>'vps-site-cloudflare-test','authentication'=>'unix_socket','approval'=>str_repeat('c',64)];
    ensure(\VpsControl\SiteDataJobs::validMariaPlan($maPlan),'Plano MariaDB inválido.');
    ensure(\VpsControl\SiteDataJobs::mariaApplyParams($db,'tenant',$maPlan,$maPlan['approval'],'yes','yes')===array_replace($maParams,['action'=>'mariadb-tenant-apply','approval'=>$maPlan['approval'],'snapshot'=>true]),'Plano MariaDB alterado.');
    $maHost=['scope'=>'host','component'=>'mariadb','memory_mib'=>350,'socket'=>'/run/vps-control-mariadb/mariadb.sock','approval'=>str_repeat('d',64)];
    ensure(\VpsControl\SiteDataJobs::mariaApplyParams(null,'host',$maHost,$maHost['approval'],'yes','yes')===['action'=>'mariadb-host-apply','approval'=>$maHost['approval'],'snapshot'=>true],'Plano host inválido.');
    ensure(!\VpsControl\SiteDataJobs::validMariaPlan(array_replace($maPlan,['user'=>'root'])),'Usuário MariaDB inadequado aceito.');
    ensure(!\VpsControl\SiteDataJobs::validMariaPlan(array_replace($maHost,['socket'=>'/tmp/outro.sock'])),'Socket arbitrário aceito.');
    try {\VpsControl\SiteDataJobs::mariaApplyParams($db,'tenant',array_replace($maPlan,['fingerprint'=>str_repeat('e',64)]),$maPlan['approval'],'yes','yes');throw new RuntimeException('Fingerprint MariaDB alterado aceito.');}catch(DomainException){}
    try {\VpsControl\SiteDataJobs::mariaApplyParams(null,'host',$maPlan,$maPlan['approval'],'yes','yes');throw new RuntimeException('Plano de tenant em host aceito.');}catch(DomainException){}
    try {\VpsControl\SiteDataJobs::mariaApplyParams($db,'tenant',$maPlan,$maPlan['approval'],'no','yes');throw new RuntimeException('Snapshot MariaDB ausente aceito.');}catch(DomainException){}

    ensure(\VpsControl\SiteDataJobs::hostingParams($db,['slug'=>'cloudflare-test','action'=>'tls-enable'])===
        ['slug'=>'cloudflare-test','action'=>'tls-enable'], 'TLS nao validado.');
    ob_start();
    sitesPage($db,['username'=>'admin-test','csrf_token'=>'synthetic-csrf']);
    $tlsPage=ob_get_clean();
    ensure(str_contains($tlsPage,'name="action" value="publish"')
        &&!str_contains($tlsPage,'name="action" value="tls-enable"')&&str_contains($tlsPage,'<th>SSL</th>')&&str_contains($tlsPage,'Não verificado'),'Publicacao automatica ou status TLS ausente.');
    $db->exec("DELETE FROM site_domains WHERE site_id=".(int)$public);
    $db->exec("DELETE FROM sites WHERE id=".(int)$public);
    foreach (['files'=>['Listar arquivos','Criar arquivo'],'sqlite'=>['Listar bancos','Criar banco']] as $tab=>[$read,$write]) {
        $_GET['tab']=$tab;
        ob_start();
        sitesPage($db,['username'=>'admin-test','csrf_token'=>'synthetic-csrf']);
        $view=ob_get_clean();
        ensure(str_contains($view,$read)&&str_contains($view,$write)&&!str_contains($view,'name="code"')&&str_contains($view,'name="confirm"'),'Formulários por operação ausentes ou código operacional indevido.');
        $forms=explode('<form',$view);
        foreach ($forms as $form) {
            if (str_contains($form,'name="action" value="list"')) {
                ensure(!str_contains(explode('</form>',$form)[0],'name="code"'),'Leitura passou a exigir TOTP.');
            }
        }
    }
    unset($_GET['tab']);
    // Synthetic additive migration only. The live migration is not bundled
    // with the code-only updater and requires a separate reviewed transaction.
    $legacyTarget=SiteInventory::publicationTarget($db,'fase4a');
    try {SiteInventory::register($db,'python-test','python.test',true,1,time(),'python-wsgi');throw new RuntimeException('Python aceito sem esquema.');}catch(DomainException){}
    $db->exec("ALTER TABLE sites ADD COLUMN runtime TEXT NOT NULL DEFAULT 'php' CHECK(runtime IN ('php','python-wsgi','python-asgi'))");
    $db->exec('PRAGMA user_version=6');
    ensure(PanelDatabase::version($db)===6,'Esquema 6 de fixture nao reconhecido.');
    ensure(SiteInventory::publicationTarget($db,'fase4a')['fingerprint']===$legacyTarget['fingerprint'],'Fingerprint legado alterado.');
    $pythonId=SiteInventory::register($db,'python-test','python.test',true,1,time(),'python-wsgi');
    $python=SiteInventory::publicationTarget($db,'python-test');
    ensure($python['runtime']==='python-wsgi'&&$python['id']===$pythonId,'Stack Python nao persistida.');
    $python['runtime']='python-asgi';
    ensure(SiteInventory::publicationFingerprint($python,['python.test'])!==$python['fingerprint'],'Stacks nao alteram identidade.');
    try {\VpsControl\SiteDataJobs::publicationParams($db,'python-test',true);throw new RuntimeException('Python publicado como PHP.');}catch(DomainException){}
    $db->exec("DELETE FROM sites WHERE slug='python-test'");
    if (in_array('--sites-only',$argv??[],true)) {
        echo "OK cadastro simplificado, abas e formulários separados; teste de dashboard Linux não solicitado.\n";
        return;
    }
    $name = 'admin-test';
    $token = 'synthetic-csrf';
    $nonce = 'synthetic-nonce';
    $range = '1h';
    $section = 'admin';
    ob_start();
    require __DIR__ . '/../../src/resources/admin.php';
    $dashboard = ob_get_clean();
    ensure(str_contains($dashboard, 'href="/admin" aria-current="page"') &&
        str_contains($dashboard, 'href="/sites"'), 'Menu da visão geral não renderizou.');
    ensure(!str_contains($dashboard,'Componentes · Instalar recursos')&&str_contains($dashboard,'id="metrics"'),'Visão geral deve concentrar métricas.');
    $section='components'; ob_start(); require __DIR__ . '/../../src/resources/admin.php'; $componentsPage=ob_get_clean();
    ensure(str_contains($componentsPage,'href="/admin?section=components" aria-current="page"')&&!str_contains($componentsPage,'id="metrics"'),'Página de componentes separada ausente.');
    foreach(['backups'=>'Backups do painel','security'=>'Segurança da conta','settings'=>'Fuso horário do servidor'] as $section=>$label) {
        ob_start(); require __DIR__ . '/../../src/resources/admin.php'; $page=ob_get_clean();
        ensure(str_contains($page,$label)&&!str_contains($page,'Componentes · Instalar recursos')&&str_contains($page,'aria-current="page"'),'Seção separada não renderizou.');
    }
    // This fixture has no privileged agent. The components page must never expose
    // mutation forms when maintenance state cannot be determined. Exercise
    // each real render decision independently with synthetic snapshots.
    ensure(str_contains($componentsPage,'maintenancePoll')&&!str_contains($componentsPage,'value="components.maintenance-plan"')
        &&!str_contains($componentsPage,'value="components.sftp-smoke"')&&!str_contains($componentsPage,'value="components.python-smoke"'),
        'Formularios de manutencao expostos sem estado confirmado.');
    $installed=['sftp-password'=>'Pacote instalado','python'=>'Pacote instalado'];
    $available=['available'=>true,'blocked'=>false,'pending_age'=>null];
    $none=['prepare'=>false,'sftp_smoke'=>false,'python_smoke'=>false];
    ensure(\VpsControl\ComponentJobs::preparationControls(['available'=>false],$installed)===$none,'Agente ausente nao bloqueou.');
    ensure(\VpsControl\ComponentJobs::preparationControls(array_replace($available,['blocked'=>true]),$installed)===$none,'Revisao nao bloqueou.');
    ensure(\VpsControl\ComponentJobs::preparationControls(array_replace($available,['pending_age'=>0]),$installed)===$none,'Fila nao bloqueou.');
    ensure(\VpsControl\ComponentJobs::preparationControls($available,['sftp-password'=>'Pacote ausente','python'=>'Pacote ausente'])===['prepare'=>true,'sftp_smoke'=>false,'python_smoke'=>false],'Pacote ausente nao bloqueou ensaio.');
    ensure(\VpsControl\ComponentJobs::preparationControls($available,$installed)===['prepare'=>true,'sftp_smoke'=>true,'python_smoke'=>true],'Componentes preparados nao liberaram os controles.');
    $next=static fn($c,$o,$s)=>\VpsControl\ComponentJobs::nextPreparationStep($c,$o,$s);
    $absent=['sftp-password'=>'Pacote ausente','python'=>'Pacote ausente'];
    ensure($next('sftp-password',$available,$absent)==='install','Instalacao SFTP indisponivel.');
    ensure($next('python',$available,$installed)==='verify','Teste Python indisponivel.');
    ensure($next('python',array_replace($available,['python_ready'=>true]),$installed)==='ready','Componente pronto pede nova instalacao.');
    ensure($next('sftp-password',array_replace($available,['blocked'=>true,'sftp_ready'=>true]),$installed)==='review','Pronto ignora revisao.');
    ensure($next('python',array_replace($available,['pending_age'=>2]),$installed)==='busy','Fila nao impede novo pedido.');
    ensure($next('python',['available'=>false],$absent)==='unavailable','Agente ausente libera instalacao.');
    ensure($next('sftp-password',array_replace($available,['last'=>['sftp-password'=>['status'=>'sftp-ready']],'sftp_ready'=>false]),$installed)==='recover-sftp','SFTP homologado mas em revisão deve direcionar recuperação.');
    ensure($next('sftp-password',$available,[])==='unavailable','Estado desconhecido libera instalacao.');
    ensure($next('python',array_replace($available,['last'=>['python'=>['status'=>'plan']]]),$absent)==='resume-plan','Plano anterior nao reutilizado.');
    ensure(str_contains($componentsPage,'Componentes · Instalar recursos')&&str_contains($componentsPage,'Simulação de capacidade (avançado)'),'Fluxo simplificado ausente.');
    ensure(str_contains($componentsPage,'Estado dos componentes de hospedagem')&&str_contains($componentsPage,'SFTP por senha:'), 'Estado persistente de dependencias ausente.');
    ensure(str_contains($componentsPage,'Verificar revisão administrativa'),'Diagnóstico de revisão ausente.');
    echo "OK inventário, unicidade, transação, migração e autenticação preservados.\n";
} finally {
    unset($db);
    foreach (glob($directory . DIRECTORY_SEPARATOR . '*') ?: [] as $file) {
        unlink($file);
    }
    rmdir($directory);
}
