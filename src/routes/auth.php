<?php
declare(strict_types=1);

use VpsControl\Authentication;
use VpsControl\AttemptLimiter;
use VpsControl\Mfa;
use VpsControl\PanelDatabase;
use VpsControl\SiteInventory;

require_once __DIR__.'/../resources/auth_style.php';

const AUTH_METHODS = [
    '/login' => ['GET', 'POST'], '/mfa' => ['GET', 'POST'], '/admin' => ['GET', 'POST'],
    '/logout' => ['POST'], '/sessions/revoke-others' => ['POST'], '/recovery/codes' => ['POST'],
    '/sites' => ['GET', 'POST'],
];

function sessionCookie(string $value, int $expires = 0): void
{
    setcookie('__Host-vps_control_session', $value, [
        'expires' => $expires, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Strict',
    ]);
}

function redirectTo(string $path): void
{
    header('Location: ' . $path, true, 303);
}

function temporarilyLimited(int $retry): bool
{
    if ($retry === 0) {
        return false;
    }
    http_response_code(429);
    header('Retry-After: ' . $retry);
    echo '{"status":"too_many_attempts"}';
    return true;
}

function html(string $text): string
{
    return htmlspecialchars($text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function panelNavigation(string $active): string
{
    $admin = $active === 'admin' ? ' aria-current="page"' : '';
    $sites = $active === 'sites' ? ' aria-current="page"' : '';
    return '<nav class="section-nav" aria-label="Menu principal">'
        . '<a href="/admin"' . $admin . '>Visão geral</a>'
         . '<a href="/sites"' . $sites . '>Sites</a>'
        . '<a href="/sites#dominios">Domínios</a><a href="/sites#dados">Arquivos e bancos</a>'
        . '<a href="/admin#componentes">Componentes</a><a href="/admin#seguranca">Segurança</a>'
        . '<a href="/admin#atualizacoes">Atualizações</a></nav>';
}

function loginForm(string $csrf, bool $failed = false): void
{
    header('Content-Type: text/html; charset=UTF-8');
    if ($failed) {
        http_response_code(401);
    }
    $nonce = base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; style-src 'nonce-$nonce'");
    $style = authAppearance($nonce);
    $release = html(panelReleaseLabel());
    $token = html($csrf);
    $message = $failed ? '<p role="alert">Usuário ou senha incorretos.</p>' : '';
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Entrar no VPS Control</title>$style
<main><div class="brand"><span>▰</span> VPS Control</div><h1>Entrar no VPS Control</h1>
<p>Administração segura do seu servidor.</p>
$message
<form method="post" action="/login">
<input type="hidden" name="csrf" value="$token">
<p><label>Usuário <input name="username" autocomplete="username" required maxlength="64"></label></p>
<p><label>Senha <input type="password" name="password" autocomplete="current-password" required></label></p>
<button>Entrar</button>
</form><footer>$release</footer></main></html>
HTML;
}

function adminPage(array $session, bool $refresh): void
{
    $range = $_GET['range'] ?? '1h';
    require_once __DIR__ . '/../resources/dashboard.php';
    if (!is_string($range) || !isset(\VpsControl\Dashboard::WINDOWS[$range])) {
        http_response_code(400);
        return;
    }
    header('Content-Type: text/html; charset=UTF-8');
    if ($refresh) {
        header('X-Dashboard: metrics');
        dashboardContent($range);
        return;
    }
    $name = html($session['username']);
    $token = html($session['csrf_token']);
    $nonce = base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; "
        . "style-src 'nonce-$nonce'; script-src 'nonce-$nonce'; connect-src 'self'");
    require __DIR__ . '/../resources/admin.php';
}

function sitesPage(PDO $database, array $session, ?string $message = null, int $status = 200): void
{
    http_response_code($status);
    header('Content-Type: text/html; charset=UTF-8');
    $nonce = base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; style-src 'nonce-$nonce'");
    $token = html($session['csrf_token']);
    $name = html($session['username']);
    $navigation = panelNavigation('sites');
    $notice = $message === null ? '' : '<p role="status">' . html($message) . '</p>';
    $rows = '';
    foreach (SiteInventory::list($database) as $site) {
        $rows .= '<tr><td>' . html($site['slug']) . '</td><td>' . html($site['primary_domain']) .
            '</td><td>PHP 8.4 + HTML/CSS/JS</td><td>' . html($site['state']) . '</td></tr>';
    }
    $domains = '';
    $siteOptions = '';
    foreach (SiteInventory::list($database) as $site) {
        $siteOptions .= '<option value="'.(int)$site['id'].'">'.html($site['slug']).'</option>';
        foreach (SiteInventory::domains($database,(int)$site['id']) as $entry) {
            $domains .= '<tr><td>'.html($entry['domain']).'</td><td>'.html($site['slug']).'</td><td>'.html($entry['domain']===$site['primary_domain']?'Principal':'Adicional (inventário)').'</td></tr>';
        }
    }
    require_once __DIR__.'/../app/SiteDataJobs.php';
    require_once __DIR__.'/../resources/site_data.php';
    $dataPanel=siteDataPanel($database,$session);
    $hostingNotice='';
    $hostingJob=$_GET['hosting_job']??null;
    $hostingProof=$_GET['hosting_proof']??null;
    if ($hostingJob!==null||$hostingProof!==null) {
        try {
            $state=\VpsControl\SiteDataJobs::hostingStatus($hostingJob,$hostingProof,$session);
            $label=['queued'=>'Na fila','running'=>'Em execução','done'=>'Concluído',
                    'failed'=>'Recusado','review'=>'Revisão administrativa necessária',
                    'unknown'=>'Resultado indisponível'][$state];
            $hostingNotice='<p role="status">'.html($label).'</p>';
            if (in_array($state,['queued','running'],true)) {
                $hostingNotice.='<p><a href="/sites?hosting_job='.html($hostingJob).'&amp;hosting_proof='.html($hostingProof).'#hospedagem">Atualizar estado</a></p>';
            }
        } catch (Throwable) {
            $hostingNotice='<p role="status">Consulta indisponível.</p>';
        }
    }
    $reserveOptions=''; $activateOptions='';
    foreach (SiteInventory::list($database) as $site) {
        $option='<option value="'.html($site['slug']).'">'.html($site['primary_domain']).' ('.html($site['slug']).')</option>';
        if (in_array($site['state'],['draft','reserved'],true)) $reserveOptions.=$option;
        if ($site['state']==='reserved'&&(int)$site['local_only']===0) $activateOptions.=$option;
    }
    $hostingForms='';
    foreach (['reserve'=>[$reserveOptions,'Reservar conta isolada'],'activate'=>[$activateOptions,'Ativar HTTP público']] as $action=>[$options,$label]) {
        if ($options==='') continue;
        $hostingForms.='<form method="post" action="/sites"><input type="hidden" name="csrf" value="'.$token.'"><input type="hidden" name="operation" value="hosting.submit"><input type="hidden" name="action" value="'.$action.'"><label>Site <select name="slug" required>'.$options.'</select></label><label><input type="checkbox" name="confirm" value="yes" required> Confirmo a operação administrativa.</label><label>Código TOTP atual <input name="code" inputmode="numeric" required maxlength="6" pattern="[0-9]{6}" autocomplete="one-time-code"></label><button>'.html($label).'</button></form>';
    }
    if ($hostingForms==='') $hostingForms='<p>Nenhum site elegível neste momento.</p>';
    echo <<<HTML
<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sites · VPS Control</title><style nonce="$nonce">*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#142841;font:15px/1.5 system-ui,sans-serif}header{background:#10243b;color:white}header>div,main{width:min(1110px,93%);margin:auto}header>div{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:14px 0}header b{font-size:19px}header b span{color:#63e2cd}.account{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.section-nav{display:flex;gap:6px}.section-nav a{color:white;text-decoration:none;padding:8px 13px;border-radius:7px;font-weight:600}.section-nav a:hover,.section-nav a[aria-current]{background:#28618b}main{padding:32px 0;max-width:780px}article{background:white;border:1px solid #dfe6ee;border-radius:15px;padding:22px}h1{margin:0 0 8px}input,button,select,textarea{max-width:100%;font:inherit;padding:9px;border:1px solid #cbd6e2;border-radius:7px}button{cursor:pointer}header button{background:transparent;color:white;border-color:#526881}label{display:block;margin:14px 0}table{width:100%;border-collapse:collapse}td,th{padding:10px;border-bottom:1px solid #dfe6ee;text-align:left}p[role=status]{color:#a43}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f5f9;padding:10px}details{margin:14px 0}@media(min-width:1050px){header{position:fixed;inset:0 auto 0 0;width:216px}header>div{width:100%;padding:22px 16px;align-items:stretch;flex-direction:column}.section-nav{flex-direction:column}.account{margin-top:18px}main{margin-left:236px;width:calc(100% - 260px);max-width:1100px}}@media(prefers-color-scheme:dark){body{background:#101b29;color:#e1eaf3}article{background:#192b3e;border-color:#33495e}input,button,select,textarea,pre{background:#112133;color:#e1eaf3;border-color:#526881}td,th{border-color:#33495e}p[role=status]{color:#ffc58c}}@media(max-width:600px){table{font-size:13px;overflow-wrap:anywhere}}</style>
<header><div><b><span>▰</span> VPS Control</b>$navigation<div class="account">$name<form method="post" action="/logout"><input type="hidden" name="csrf" value="$token"><button>Sair</button></form></div></div></header>
<main><article><h1 id="dominios">Domínios e hospedagem</h1>
<p>O cadastro apenas reserva o nome no inventário. Não consulta DNS nem ativa o site. A instalação exige uma operação separada.</p>$notice
<table><thead><tr><th>Identificador</th><th>Domínio principal</th><th>Ambiente</th><th>Estado</th></tr></thead><tbody>$rows</tbody></table>
<h2>Ativar aplicação Python preparada</h2>
<p>Inicia apenas unidades previamente instaladas. A solicitação entra na fila do agente.</p>
<form method="post" action="/sites"><input type="hidden" name="csrf" value="$token">
<input type="hidden" name="operation" value="python.activate">
<label>Identificador <input name="slug" required pattern="[a-z][a-z0-9-]{1,18}[a-z0-9]"></label>
<label><input type="checkbox" name="confirm" value="yes" required> Confirmo a ativação administrativa.</label><label>Código TOTP atual <input name="code" inputmode="numeric" required maxlength="6" pattern="[0-9]{6}" autocomplete="one-time-code"></label><button>Solicitar ativação Python</button></form>
<form method="post" action="/sites"><input type="hidden" name="csrf" value="$token">
<input type="hidden" name="operation" value="python.status">
<label>Protocolo <input name="job" required maxlength="36"></label>
<button>Consultar ativação</button></form>
<h2 id="hospedagem">Ativação de hospedagem</h2><p>Reserve primeiro uma conta isolada. Depois solicite a ativação HTTP de um domínio público reservado. O DNS deve apontar para o IP aprovado pelo administrador; a operação não cria registros DNS nem emite certificado SSL.</p>$hostingNotice$hostingForms
<h2>Adicionar domínio ou subdomínio</h2><p>PHP inclui HTML, CSS, JavaScript e SQLite. Arquivos estáticos não exigem execução PHP. Nesta entrega, o cadastro público é um rascunho, sem publicar DNS, Nginx ou SSL.</p><form method="post" action="/sites"><input type="hidden" name="csrf" value="$token">
<label>Identificador <input name="slug" required maxlength="20" pattern="[a-z][a-z0-9-]{1,18}[a-z0-9]"></label>
<label>Domínio completo <input name="domain" required maxlength="253" placeholder="app.exemplo.com.br"></label>
<label>Ambiente <select name="visibility"><option value="public">Domínio público (rascunho)</option><option value="local">DEV local (.test)</option></select></label>
<button>Cadastrar como rascunho</button></form>
<h2>Domínios adicionais</h2><p>O vínculo registra um alias no inventário, sem ativar o servidor web.</p>
<table><thead><tr><th>Domínio</th><th>Site</th><th>Tipo</th></tr></thead><tbody>$domains</tbody></table>
<form method="post" action="/sites"><input type="hidden" name="csrf" value="$token"><input type="hidden" name="operation" value="domain.add">
<label>Site <select name="site_id" required>$siteOptions</select></label><label>Domínio adicional <input name="domain" required maxlength="253" placeholder="www.exemplo.com.br"></label><button>Vincular no inventário</button></form>$dataPanel</article></main></html>
HTML;
}

function mfaForm(array $challenge, ?string $secret, bool $failed = false): void
{
    header('Content-Type: text/html; charset=UTF-8');
    if ($failed) {
        http_response_code(401);
    }
    $csrf = html($challenge['csrf_token']);
    $message = $failed ? '<p role="alert">Código inválido, expirado ou já usado.</p>' : '';
    $title = $secret === null ? 'Confirmar segundo fator' : 'Configurar autenticador';
    $nonce = base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; script-src 'nonce-$nonce'; style-src 'nonce-$nonce'");
    $style = authAppearance($nonce);
    $release = html(panelReleaseLabel());
    $setup = '';
    $recovery = '';
    if ($secret === null) {
        $recovery = <<<HTML
<form method="post" action="/mfa">
<input type="hidden" name="csrf" value="$csrf"><input type="hidden" name="factor" value="recovery">
<p><label>Código de recuperação <input name="code" required maxlength="35" autocomplete="off"></label></p>
<button>Usar código de recuperação</button>
</form>
HTML;
    } else {
        $seed = html($secret);
        $account = rawurlencode($challenge['username']);
        $library = file_get_contents(__DIR__ . '/../resources/qrcode.js');
        $setup = <<<HTML

<p>No aplicativo autenticador, adicione uma conta e escaneie o QR Code. Depois, digite o código de 6 dígitos.</p>
<canvas id="totp-qr" hidden aria-label="QR Code para cadastrar o VPS Control"></canvas>
<details open id="manual"><summary>Usar chave manual</summary>
<p>Selecione TOTP, 6 dígitos e 30 segundos.</p><code id="totp-secret">$seed</code></details>
<p>Guarde a chave em segredo. Não compartilhe esta tela.</p>
<script nonce="$nonce">
$library
(() => {
    const seed = document.getElementById('totp-secret').textContent;
    const qr = qrcode(0, 'M');
    qr.addData('otpauth://totp/VPS%20Control:$account?secret=' + seed +
        '&issuer=VPS%20Control&algorithm=SHA1&digits=6&period=30');
    qr.make();
    const canvas = document.getElementById('totp-qr');
    const n = qr.getModuleCount();
    const scale = Math.floor(370 / (n + 8));
    canvas.width = canvas.height = (n + 8) * scale;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = 'white';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = 'black';
    for (let y = 0; y < n; y++) {
        for (let x = 0; x < n; x++) {
            if (qr.isDark(y, x)) ctx.fillRect((x+4)*scale, (y+4)*scale, scale, scale);
        }
    }
    canvas.hidden = false;
    document.getElementById('manual').open = false;
})();
</script>
HTML;
    }
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>$title</title>$style<main><div class="brand"><span>▰</span> VPS Control</div><h1>$title</h1>
$message
$setup
<form method="post" action="/mfa">
<input type="hidden" name="csrf" value="$csrf"><input type="hidden" name="factor" value="totp">
<p><label>Código do autenticador <input name="code" inputmode="numeric" required pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code"></label></p>
<button>Confirmar</button></form>
$recovery
<form method="post" action="/logout"><input type="hidden" name="csrf" value="$csrf"><button>Cancelar</button></form>
<footer>$release</footer></main></html>
HTML;
}

function recoveryCodesPage(array $codes): void
{
    header('Content-Type: text/html; charset=UTF-8');
    $nonce = base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; style-src 'nonce-$nonce'");
    $style = authAppearance($nonce);
    $list = '';
    foreach ($codes as $code) {
        $list .= '<li><code>' . html($code) . '</code></li>';
    }
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Códigos de recuperação</title>$style<main><h1>Códigos de recuperação</h1>
<p>Guarde estes códigos em local seguro. Cada código pode ser usado uma vez e esta é a única exibição deste conjunto.</p>
<ul>$list</ul><p><a href="/admin">Voltar à administração</a></p></main></html>
HTML;
}

function authRequest(string $path, string $method): void
{
    if (($_SERVER['HTTPS'] ?? '') !== 'on') {
        http_response_code(403);
        echo '{"status":"https_required"}';
        return;
    }

    if (!in_array($method, AUTH_METHODS[$path], true)) {
        http_response_code(405);
        header('Allow: ' . implode(', ', AUTH_METHODS[$path]));
        return;
    }
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
    header('Referrer-Policy: no-referrer');

    $database = getenv('VPS_CONTROL_DATABASE', true);
    $keyPath = getenv('VPS_CONTROL_MFA_KEY', true);
    if (!is_string($database) || $database === '' || !is_string($keyPath) || $keyPath === '') {
        throw new RuntimeException('Banco ou chave de MFA sem configuração.');
    }

    require_once __DIR__ . '/../../vendor/autoload.php';
    require_once __DIR__ . '/../app/Mfa.php';
    require_once __DIR__ . '/../app/AttemptLimiter.php';
    $connection = PanelDatabase::open($database);
    if (!in_array(PanelDatabase::version($connection), [4, 5], true)) {
        throw new RuntimeException('Migração de segurança pendente.');
    }
    $key = Mfa::readKey($keyPath);
    $mfa = new Mfa($connection, $key);
    $auth = new Authentication($connection, $mfa);
    $limits = new AttemptLimiter($connection, $key);
    $origin = $limits->origin($_SERVER['REMOTE_ADDR'] ?? '');
    $now = time();
    $cookie = $_COOKIE['__Host-vps_control_session'] ?? null;
    $session = $auth->session(is_string($cookie) ? $cookie : null, $now);
    $signedIn = $session !== null && $session['administrator_id'] !== null;
    $challenge = $session !== null && !$signedIn ? $auth->challenge($session, $now) : null;

    if ($method === 'POST') {
        $csrf = $_POST['csrf'] ?? null;
        if ($session === null || !is_string($csrf) || !hash_equals($session['csrf_token'], $csrf)) {
            http_response_code(403);
            echo '{"status":"invalid_csrf"}';
            return;
        }
    }

    if ($path === '/logout') {
        $auth->signOut($session, $now, $origin);
        sessionCookie('', $now - 3600);
        redirectTo('/login');
        return;
    }

    if ($path === '/login') {
        if ($signedIn) {
            redirectTo('/admin');
            return;
        }
        if ($challenge !== null) {
            redirectTo('/mfa');
            return;
        }
        if ($method === 'GET') {
            if ($session === null) {
                if (temporarilyLimited($limits->form($origin, $now))) {
                    return;
                }
                $session = $auth->startAnonymous($now);
                sessionCookie($session['token']);
            }
            loginForm($session['csrf_token']);
            return;
        }

        $username = $_POST['username'] ?? null;
        $password = $_POST['password'] ?? null;
        $username = is_string($username) && strlen($username) <= 64 ? $username : '';
        $password = is_string($password) && strlen($password) <= 512 && !str_contains($password, "\0") ? $password : '';
        if (temporarilyLimited($limits->password($username, $origin, $now))) {
            return;
        }
        $active = $auth->signIn($session, $username, $password, $now, $origin);
        if ($active === null) {
            loginForm($session['csrf_token'], true);
            return;
        }
        sessionCookie($active['token']);
        redirectTo('/mfa');
        return;
    }

    if ($path === '/mfa') {
        if ($challenge === null) {
            redirectTo($signedIn ? '/admin' : '/login');
            return;
        }
        if ($method === 'GET') {
            mfaForm($challenge, $mfa->enrollment($challenge));
            return;
        }

        if (temporarilyLimited($limits->factor($challenge['username'], $origin, $now, (int) $challenge['mfa_administrator_id']))) {
            return;
        }

        $code = $_POST['code'] ?? null;
        $factor = $_POST['factor'] ?? null;
        $active = $auth->verifyChallenge($session,
            is_string($code) && strlen($code) <= 35 && in_array($factor, ['totp', 'recovery'], true) ? $code : '',
            $factor === 'recovery', $now, $origin);
        if ($active === null) {
            $challenge = $auth->challenge($session, $now);
            if ($challenge === null) {
                sessionCookie('', $now - 3600);
                redirectTo('/login');
                return;
            }
            mfaForm($challenge, $mfa->enrollment($challenge), true);
            return;
        }
        sessionCookie($active['token']);
        if ($active['recovery_codes'] !== []) {
            recoveryCodesPage($active['recovery_codes']);
        } else {
            redirectTo('/admin');
        }
        return;
    }

    if (!$signedIn) {
        redirectTo($challenge === null ? '/login' : '/mfa');
        return;
    }
    require_once __DIR__.'/../app/AdminBoundary.php';
    if (!\VpsControl\AdminBoundary::allows($connection,$session)) {
        http_response_code(403);
        echo '{"status":"super_admin_required"}';
        return;
    }
    $refresh = $method === 'GET' && $path === '/admin' && ($_GET['refresh'] ?? null) === '1';
    if (!$refresh && !$auth->touch($session, $now)) {
        redirectTo('/login');
        return;
    }

    if ($path === '/recovery/codes') {
        if (temporarilyLimited($limits->factor($session['username'], $origin, $now, (int) $session['administrator_id']))) {
            return;
        }
        $code = $_POST['code'] ?? null;
        $codes = $mfa->renewCodes($session, is_string($code) && strlen($code) === 6 ? $code : '', $now, $origin);
        if ($codes === null) {
            http_response_code(401);
            echo '{"status":"invalid_or_unavailable_code"}';
        } else {
            recoveryCodesPage($codes);
        }
        return;
    }

    if ($path === '/sessions/revoke-others') {
        $auth->revokeOtherSessions($session, $now, $origin);
        redirectTo('/admin');
        return;
    }

    if ($path === '/sites') {
        require_once __DIR__ . '/../app/SiteInventory.php';
        require_once __DIR__.'/../app/SiteDataJobs.php';
        if ($method === 'GET') {
            if (($_GET['data_download']??null)==='1') {
                try {
                    $result=\VpsControl\SiteDataJobs::status($_GET['data_job']??null,$_GET['proof']??null,$session);
                    $raw=base64_decode($result['output']??'',true);
                    if (($result['status']??null)!=='done'||($result['format']??null)!=='file'||!is_string($raw)||strlen($raw)>2048) throw new RuntimeException();
                    header('Content-Type: application/octet-stream');
                    header('Content-Disposition: attachment; filename="arquivo.bin"');
                    echo $raw;
                } catch (Throwable) { http_response_code(404); }
                return;
            }
            sitesPage($connection, $session);
            return;
        }
        if (($_POST['operation']??null)==='hosting.submit') {
            try {
                $params=\VpsControl\SiteDataJobs::hostingParams($connection,$_POST);
                if (($_POST['confirm']??null)!=='yes') throw new DomainException();
                if (temporarilyLimited($limits->factor($session['username'],$origin,$now,(int)$session['administrator_id']))) return;
                $code=$_POST['code']??null;
                if (!is_string($code)||!preg_match('/\A[0-9]{6}\z/D',$code)||!$mfa->authorizeComponent($session,$code,$now)) {
                    sitesPage($connection,$session,'TOTP inválido ou reutilizado.',401); return;
                }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: hosting administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$params['action'].' slug='.$params['slug']);
                redirectTo('/sites?hosting_job='.$job.'&hosting_proof='.\VpsControl\SiteDataJobs::hostingProof($job,$session).'#hospedagem');
            } catch (Throwable) {
                sitesPage($connection,$session,'Operação de hospedagem recusada ou worker indisponível.',409);
            }
            return;
        }
        if (($_POST['operation']??null)==='data.submit') {
            try {
                $p=\VpsControl\SiteDataJobs::fromPost($connection,$_POST);
                if (!\VpsControl\SiteDataJobs::readOnly($p)) {
                    if (($_POST['confirm']??null)!=='yes') throw new DomainException();
                    if (temporarilyLimited($limits->factor($session['username'],$origin,$now,(int)$session['administrator_id']))) return;
                    $code=$_POST['code']??null;
                    if (!is_string($code)||!preg_match('/\A[0-9]{6}\z/D',$code)||!$mfa->authorizeComponent($session,$code,$now)) {
                        sitesPage($connection,$session,'TOTP inválido ou reutilizado.',401); return;
                    }
                }
                $job=\VpsControl\SiteDataJobs::submit($p);
                error_log('VPS Control: site data administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$p['kind'].'.'.$p['action']);
                redirectTo('/sites?data_job='.$job.'&proof='.\VpsControl\SiteDataJobs::proof($job,$session).'#dados');
            } catch (Throwable) {
                sitesPage($connection,$session,'Operação de dados recusada ou worker indisponível.',409);
            }
            return;
        }
        if (($_POST['operation'] ?? '') === 'python.status') {
            require_once __DIR__.'/../app/PythonActivation.php';
            try {
                $state = \VpsControl\PythonActivation::status($_POST['job'] ?? null);
                $label = ['queued'=>'Na fila','active'=>'Ativo','failed'=>'Falha na ativação','unknown'=>'Resultado indisponível'][$state];
                sitesPage($connection,$session,$label);
            } catch (Throwable $error) {
                sitesPage($connection,$session,'Consulta indisponível.',409);
            }
            return;
        }
        if (($_POST['operation'] ?? '') === 'python.activate') {
            if (($_POST['confirm']??null)!=='yes') { http_response_code(400); return; }
            if (temporarilyLimited($limits->factor($session['username'],$origin,$now,(int)$session['administrator_id']))) return;
            $code=$_POST['code']??null;
            if (!is_string($code)||!preg_match('/\A[0-9]{6}\z/D',$code)||!$mfa->authorizeComponent($session,$code,$now)) {
                sitesPage($connection,$session,'TOTP inválido ou reutilizado.',401); return;
            }
            require_once __DIR__.'/../app/PythonActivation.php';
            try {
                $job = \VpsControl\PythonActivation::submit($connection, $_POST['slug'] ?? null);
                sitesPage($connection,$session,'Ativação solicitada. Protocolo '.$job.'. Consulte o protocolo abaixo.');
            } catch (Throwable $error) {
                sitesPage($connection,$session,'Ativação indisponível ou site inválido.',409);
            }
            return;
        }
        if (($_POST['operation']??null)==='domain.add') {
            try {
                $id=$_POST['site_id']??null; $domain=$_POST['domain']??null;
                if (!is_string($id)||!preg_match('/\A[1-9][0-9]{0,9}\z/D',$id)||!is_string($domain)) throw new DomainException();
                SiteInventory::addDraftDomain($connection,(int)$id,$domain,$now);
                redirectTo('/sites#dominios');
            } catch (DomainException|PDOException $error) { sitesPage($connection,$session,'Domínio inválido, duplicado ou site não é rascunho.',409); }
            return;
        }
        $slug = $_POST['slug'] ?? null;
        $domain = $_POST['domain'] ?? null;
        if (!is_string($slug) || !is_string($domain)) {
            sitesPage($connection, $session, 'Dados inválidos.', 400);
            return;
        }
        try {
            $visibility=$_POST['visibility']??'local';
            if (!in_array($visibility,['local','public'],true)) throw new DomainException();
            SiteInventory::register($connection, $slug, $domain, $visibility==='local', (int) $session['administrator_id'], $now);
        } catch (DomainException) {
            sitesPage($connection, $session, 'Identificador ou domínio inválido.', 400);
            return;
        } catch (PDOException $error) {
            if (($error->errorInfo[0] ?? '') !== '23000') {
                throw $error;
            }
            sitesPage($connection, $session, 'Identificador ou domínio já cadastrado.', 409);
            return;
        }
        redirectTo('/sites');
        return;
    }

    if ($path==='/admin' && $method==='POST') {
        require_once __DIR__.'/../app/ComponentJobs.php';
        if (($_POST['operation']??null)!=='components.prepare' ||
            !\VpsControl\ComponentJobs::allowed($_POST['component']??null) || ($_POST['confirm']??null)!=='yes') {
            http_response_code(400); return;
        }
        if (temporarilyLimited($limits->factor($session['username'],$origin,$now,(int)$session['administrator_id']))) return;
        $code=$_POST['code']??null;
        if (!is_string($code) || !preg_match('/\A[0-9]{6}\z/D',$code) || !$mfa->authorizeComponent($session,$code,$now)) {
            http_response_code(401); echo '{"status":"invalid_factor"}'; return;
        }
        try {
            $job=\VpsControl\ComponentJobs::prepare($_POST['component']);
            error_log('VPS Control: component '.$_POST['component'].' approval administrator='.(int)$session['administrator_id'].' job='.$job);
            redirectTo('/admin?component_job='.$job.'#componentes');
        } catch (Throwable $error) {
            http_response_code(409); echo '{"status":"component_unavailable"}';
        }
        return;
    }
    adminPage($session, $refresh);
}
