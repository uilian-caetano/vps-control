<?php
declare(strict_types=1);

function siteDataPanel(PDO $db,array $session,string $kind='files'): string
{
    if (!in_array($kind,['files','sqlite'],true)) throw new DomainException('Área inválida.');
    $token=html($session['csrf_token']);
    $options='';
    foreach (\VpsControl\SiteInventory::list($db) as $site) {
        if (!in_array($site['state'],['reserved','active'],true)) continue;
        $options.='<option value="'.html($site['slug']).'">'.html($site['primary_domain']).'</option>';
    }
    $heading=$kind==='files'?'Arquivos':'Bancos de dados SQLite';
    $notice='';$pending=false;
    if (isset($_GET['data_job'])) {
        try {
            $result=\VpsControl\SiteDataJobs::status($_GET['data_job'],$_GET['proof']??null,$session);
            $labels=['queued'=>'Na fila','running'=>'Executando','done'=>'Concluído','failed'=>'Recusado',
                'review'=>'Revisão necessária; não repita sem verificar','too_large'=>'Resultado excede limite web','unknown'=>'Indisponível'];
            $notice='<p role="status">'.html($labels[$result['status']]??'Indisponível').'</p>';
            $url='/sites?tab='.$kind.'&data_job='.rawurlencode($_GET['data_job']).'&proof='.rawurlencode($_GET['proof']);
            if (in_array($result['status']??null,['queued','running'],true)) {
                $pending=true;
                $notice.='<p><a href="'.html($url).'">Atualizar resultado</a></p>';
            }
            if (($result['status']??null)==='done') {
                $raw=base64_decode($result['output']??'',true);
                if (is_string($raw) && strlen($raw)<=4000) {
                    if (($result['format']??null)==='json') {
                        $decoded=json_decode($raw,true);
                        $raw=json_encode($decoded,JSON_PRETTY_PRINT|JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE)?:'';
                    }
                    if ($raw!=='' && preg_match('//u',$raw)) $notice.='<pre>'.html($raw).'</pre>';
                    if (($result['format']??null)==='file') {
                        $notice.='<p>SHA-256: '.html((string)($result['sha256']??'')).'</p>';
                        $notice.='<p><a href="'.html($url.'&data_download=1').'">Baixar arquivo</a></p>';
                    }
                }
                if (is_int($result['next']??null)) $notice.='<p>Próximo item: '.(int)$result['next'].'</p>';
            }
        } catch (Throwable) { $notice='<p role="status">Resultado indisponível.</p>'; }
    }
    if (isset($_GET['data_job'])) $notice='<div data-live-panel="'.$kind.'" aria-live="polite"><span hidden data-live-pending="'.($pending?'1':'0').'"></span><p class="muted" data-live-notice>O resultado é atualizado automaticamente.</p>'.$notice.'</div>';
    if ($options==='') return '<h2 id="dados">'.$heading.'</h2><p>Crie primeiro a conta isolada de um site.</p>'.$notice;
    $common='<input type="hidden" name="csrf" value="'.$token.'"><input type="hidden" name="operation" value="data.submit">'
        .'<input type="hidden" name="kind" value="'.$kind.'"><label>Site <select name="slug" required>'.$options.'</select></label>';
    $confirm='<label><input type="checkbox" name="confirm" value="yes" required> Confirmo esta alteração.</label>'
        .'<label>Código do autenticador <input name="code" inputmode="numeric" required maxlength="6" pattern="[0-9]{6}" autocomplete="one-time-code"></label>';
    $path='<label>Caminho dentro da pasta pública <input name="path" maxlength="1536" required placeholder="pasta/arquivo.txt"></label>';
    $listPath='<label>Pasta pública (vazio = raiz) <input name="path" maxlength="1536" placeholder="pasta"></label>';
    $offset='<label>Começar no item <input type="number" name="offset" min="0" max="100000" value="0"></label>';
    $content='<label>Conteúdo <textarea name="content" maxlength="2048" rows="5"></textarea></label>';
    $dbName='<label>Nome do banco (sem extensão) <input name="name" maxlength="48" pattern="[a-zA-Z][a-zA-Z0-9_-]{0,47}" required></label>';
    $backup='<label>Nome da cópia <input name="backup" maxlength="48" pattern="[a-zA-Z][a-zA-Z0-9_-]{0,47}" required></label>';
    $actions=$kind==='files'?[
        ['list','Listar arquivos',$listPath.$offset,false],
        ['download','Ler ou baixar arquivo',$path,false],
        ['mkdir','Criar pasta',$path,true],
        ['upload','Criar arquivo',$path.$content,true],
        ['replace','Substituir arquivo',$path.$content.'<label>SHA-256 anterior (obtido em Ler ou baixar) <input name="sha256" maxlength="64" required pattern="[0-9a-f]{64}"></label>',true],
        ['move','Mover ou renomear',$path.'<label>Novo caminho <input name="destination" maxlength="1536" required></label>',true],
        ['remove','Remover arquivo ou pasta vazia',$path,true],
        ['chmod','Alterar permissões',$path.'<label>Permissão <select name="mode"><option>600</option><option>640</option><option>644</option><option>700</option><option>750</option><option>755</option></select></label>',true],
    ]:[
        ['list','Listar bancos',$offset,false],
        ['create','Criar banco',$dbName,true],
        ['tables','Listar tabelas',$dbName.$offset,false],
        ['rows','Consultar registros',$dbName.'<label>Nome da tabela <input name="table" maxlength="128" required></label>'.$offset,false],
        ['backup','Fazer backup',$dbName.$backup,true],
        ['restore','Restaurar em novo banco',$dbName.$backup,true],
    ];
    $out='<h2 id="dados">'.$heading.'</h2><p class="muted">'.($kind==='files'?'Gerencie os arquivos do site selecionado. Informe index.php, pasta/arquivo.txt ou o caminho absoluto da pasta pública deste site. Conteúdo editável pelo painel limitado a 2 KiB.':'Consulte dados, crie bancos e faça cópias privadas.').'</p>'.$notice;
    foreach($actions as $i=>[$action,$label,$fields,$write]) {
        $out.='<details'.($i===0?' open':'').'><summary>'.html($label).'</summary><form method="post" action="/sites?tab='.$kind.'">'.$common
            .'<input type="hidden" name="action" value="'.$action.'">'.$fields.($write?$confirm:'')
            .'<button>'.html($label).'</button></form></details>';
    }
    return $out;
}
