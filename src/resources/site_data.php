<?php
declare(strict_types=1);

function siteDataPanel(PDO $db,array $session): string
{
    $token=html($session['csrf_token']);
    $options='';
    foreach (\VpsControl\SiteInventory::list($db) as $site) {
        if (!in_array($site['state'],['reserved','active'],true)) continue;
        $options.='<option value="'.html($site['slug']).'">'.html($site['slug']).'</option>';
    }
    $notice='';
    if (isset($_GET['data_job'])) {
        try {
            $result=\VpsControl\SiteDataJobs::status($_GET['data_job'],$_GET['proof']??null,$session);
            $labels=['queued'=>'Na fila','running'=>'Executando','done'=>'Concluído','failed'=>'Recusado',
                'review'=>'Revisão necessária; não repita sem verificar','too_large'=>'Resultado excede limite web','unknown'=>'Indisponível'];
            $notice='<p role="status">'.html($labels[$result['status']]??'Indisponível').'</p>';
            if (($result['status']??null)==='done') {
                $raw=base64_decode($result['output']??'',true);
                if (is_string($raw) && strlen($raw)<=4000) {
                    if (($result['format']??null)==='json') {
                        $decoded=json_decode($raw,true);
                        $raw=json_encode($decoded,JSON_PRETTY_PRINT|JSON_UNESCAPED_UNICODE|JSON_INVALID_UTF8_SUBSTITUTE)?:'';
                    }
                    if (preg_match('//u',$raw)) $notice.='<pre>'.html($raw).'</pre>';
                    if (($result['format']??null)==='file') {
                        $notice.='<p>SHA-256: '.html((string)($result['sha256']??'')).'</p>';
                        $url='/sites?data_job='.rawurlencode($_GET['data_job']).'&proof='.rawurlencode($_GET['proof']).'&data_download=1';
                        $notice.='<p><a href="'.html($url).'">Baixar arquivo</a></p>';
                    }
                }
                if (is_int($result['next']??null)) $notice.='<p>Próximo deslocamento: '.(int)$result['next'].'</p>';
            }
        } catch (Throwable) { $notice='<p role="status">Resultado indisponível.</p>'; }
    }
    if ($options==='') return '<h2 id="dados">Arquivos e bancos</h2><p>Provisione uma aplicação antes de administrar seus dados.</p>'.$notice;
    $common='<input type="hidden" name="csrf" value="'.$token.'"><input type="hidden" name="operation" value="data.submit">'
        .'<label>Aplicação <select name="slug" required>'.$options.'</select></label>';
    $confirm='<label><input type="checkbox" name="confirm" value="yes"> Confirmo alteração dos dados da aplicação.</label>'
        .'<label>TOTP atual (somente alterações) <input name="code" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></label>';
    return '<h2 id="dados">Arquivos e bancos</h2><p>Operações assíncronas por UID de site. Atualize a página para consultar o resultado. '
        .'Alterações requerem confirmação e novo TOTP. Arquivos web limitados a 2 KiB; use a CLI revisada para volumes maiores.</p>'.$notice
        .'<details><summary>Gerenciador de arquivos</summary><form method="post" action="/sites">'.$common
        .'<input type="hidden" name="kind" value="files"><label>Ação <select name="action">'
        .'<option value="list">Listar</option><option value="download">Ler / baixar</option><option value="mkdir">Criar pasta</option>'
        .'<option value="upload">Criar arquivo</option><option value="replace">Substituir arquivo</option><option value="move">Mover</option>'
        .'<option value="remove">Remover arquivo ou pasta vazia</option><option value="chmod">Permissões</option></select></label>'
        .'<label>Caminho relativo (vazio = raiz ao listar) <input name="path" maxlength="1536"></label>'
        .'<label>Deslocamento <input type="number" name="offset" min="0" max="100000" value="0"></label>'
        .'<label>Destino (mover) <input name="destination" maxlength="1536"></label>'
        .'<label>Conteúdo (criar/substituir) <textarea name="content" maxlength="2048" rows="5"></textarea></label>'
        .'<label>SHA-256 anterior (substituir) <input name="sha256" maxlength="64"></label>'
        .'<label>Modo (permissões) <select name="mode"><option>600</option><option>640</option><option>644</option>'
        .'<option>700</option><option>750</option><option>755</option></select></label>'.$confirm
        .'<button>Solicitar operação</button></form></details>'
        .'<details><summary>SQLite privado</summary><form method="post" action="/sites">'.$common
        .'<input type="hidden" name="kind" value="sqlite"><label>Ação <select name="action"><option value="list">Listar bancos</option>'
        .'<option value="create">Criar banco</option><option value="tables">Listar tabelas</option><option value="rows">Consultar registros</option>'
        .'<option value="backup">Backup</option><option value="restore">Restaurar em banco novo</option></select></label>'
        .'<label>Nome do banco <input name="name" maxlength="48"></label><label>Tabela <input name="table" maxlength="128"></label>'
        .'<label>Nome do backup <input name="backup" maxlength="48"></label>'
        .'<label>Deslocamento <input type="number" name="offset" min="0" max="100000" value="0"></label>'.$confirm
        .'<button>Solicitar operação</button></form></details>';
}
