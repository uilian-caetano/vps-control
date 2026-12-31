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
    $items=['admin'=>['/admin','Visão geral'],'sites'=>['/sites','Sites'],
        'domains'=>['/sites?tab=domains','Domínios e DNS'],'files'=>['/sites?tab=files','Arquivos e SFTP'],
        'sqlite'=>['/sites?tab=sqlite','Bancos de dados'],'logs'=>['/sites?tab=logs','Logs'],
        'components'=>['/admin?section=components','Componentes'],'backups'=>['/admin?section=backups','Backups'],
        'security'=>['/admin?section=security','Segurança'],'settings'=>['/admin?section=settings','Configurações'],
        'updates'=>['/sites?tab=updates','Atualizações']];
    $nav='<nav class="section-nav" aria-label="Menu principal">';
    foreach($items as $key=>$item)$nav.='<a href="'.$item[0].'"'.($active===$key?' aria-current="page"':'').'>'.$item[1].'</a>';
    return $nav.'</nav>';
}

function adminSection(array $query): string
{
    foreach(['componentes','component_job','maintenance_job','maintenance_error','simular','redis_job','redis_error','maria_job','maria_error'] as $key)if(isset($query[$key]))return 'components';
    if(isset($query['backup_job'])||isset($query['backup_error']))return 'backups';
    if(isset($query['timezone_job'])||isset($query['timezone_error']))return 'settings';
    if(isset($query['firewall']))return 'security';
    $value=$query['section']??'admin';
    return is_string($value)&&in_array($value,['admin','components','backups','security','settings'],true)?$value:'admin';
}

function loginForm(string $csrf, bool $failed = false): void
{
    header('Content-Type: text/html; charset=UTF-8');
    if ($failed) {
        http_response_code(401);
    }
    $nonce = base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; img-src data:; style-src 'nonce-$nonce'");
    $style = authAppearance($nonce);
    $brand = panelBrand();
    $release = html(panelReleaseLabel());
    $token = html($csrf);
    $message = $failed ? '<p role="alert">Usuário ou senha incorretos.</p>' : '';
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Entrar no VPS Control</title>$style
<main><div class="brand">$brand</div><h1>Entrar no VPS Control</h1>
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
    $section=adminSection($_GET);
    $name = html($session['username']);
    $token = html($session['csrf_token']);
    $nonce = base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; img-src data:; "
        . "style-src 'nonce-$nonce'; script-src 'nonce-$nonce'; connect-src 'self'");
    require __DIR__ . '/../resources/admin.php';
}

function sitesPage(PDO $database, array $session, ?string $message = null, int $status = 200): void
{
    http_response_code($status);
    header('Content-Type: text/html; charset=UTF-8');
    $nonce=base64_encode(random_bytes(18));
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; img-src data:; style-src 'nonce-$nonce'; script-src 'nonce-$nonce'; connect-src 'self'");
    header('Cache-Control: no-store');
    $tab=$_GET['tab']??'sites';
    if (!is_string($tab)||!in_array($tab,['sites','domains','files','sqlite','logs','sftp','python','cloudflare','updates','backups'],true)) $tab='sites';
    $operation=$_POST['operation']??null;
    if ($operation==='qa.submit'||isset($_GET['qa_job'])) $tab='updates';
    elseif ($operation==='sftp.submit'||isset($_GET['sftp_job'])) $tab='sftp';
    elseif ($operation==='backup.site'||isset($_GET['site_backup_job'])) $tab='backups';
    elseif ($operation==='redis.site'||isset($_GET['redis_site_job'])) $tab='sqlite';
    elseif ($operation==='python.schema'||isset($_GET['schema_job'])||$operation==='python.deploy'||isset($_GET['deploy_job'])) $tab='python';
    elseif ($operation==='domain.add') $tab='domains';
    elseif ($operation==='python.activate'||$operation==='python.status') $tab='python';
    elseif (in_array($operation,['logs.enable','php.profile'],true)||isset($_GET['logs_job'])||isset($_GET['profile_job'])) $tab='logs';
    elseif ($operation==='data.submit') $tab=in_array($_POST['kind']??null,['files','sqlite','logs'],true)?$_POST['kind']:'files';
    elseif ($operation==='hosting.submit'&&in_array($_POST['action']??null,['dns-configure','dns-zone-configure','dns-zone-enable'],true)) $tab='cloudflare';
    elseif ($operation==='hosting.submit'||$operation==='site.add'||(isset($_GET['hosting_job'])&&$tab!=='cloudflare')) $tab='sites';
    $navigation=panelNavigation(match($tab){'domains','cloudflare'=>'domains','files','sftp'=>'files','sqlite'=>'sqlite','logs'=>'logs','backups'=>'backups','updates'=>'updates',default=>'sites'});
    header('X-Sites-Panel: '.$tab);
    require_once __DIR__.'/../app/SiteDataJobs.php';
    require_once __DIR__.'/../resources/site_data.php';
    require __DIR__.'/../resources/sites.php';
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
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; img-src data:; script-src 'nonce-$nonce'; style-src 'nonce-$nonce'");
    $style = authAppearance($nonce);
    $brand = panelBrand();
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
<title>$title</title>$style<main><div class="brand">$brand</div><h1>$title</h1>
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
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; img-src data:; style-src 'nonce-$nonce'");
    $style = authAppearance($nonce);
    $brand = panelBrand();
    $list = '';
    foreach ($codes as $code) {
        $list .= '<li><code>' . html($code) . '</code></li>';
    }
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Códigos de recuperação</title>$style<main><div class="brand">$brand</div><h1>Códigos de recuperação</h1>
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
    if (!in_array(PanelDatabase::version($connection), [4, 5, 6], true)) {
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

    // A browser/password manager can repeat the preceding password POST
    // after the successful response has already rotated the anonymous cookie.
    // The old form's CSRF is then stale. With the exact live pending MFA
    // session, render only its existing challenge, as GET /mfa would. Never
    // re-check credentials, create a challenge, consume TOTP, or grant access.
    if ($path === '/login' && $method === 'POST' && $challenge !== null) {
        mfaForm($challenge, $mfa->enrollment($challenge));
        return;
    }

    // A duplicate request may carry the original, now-revoked anonymous
    // cookie rather than the pending cookie. Recover only the *same* pending
    // challenge after a fresh password check and exact old CSRF proof.
    if ($path==='/login' && $method==='POST' && $session===null && is_string($cookie)) {
        $oldCsrf=$_POST['csrf']??null;$name=$_POST['username']??null;$password=$_POST['password']??null;
        if (is_string($oldCsrf)&&preg_match('/\A[a-f0-9]{64}\z/D',$oldCsrf)
            &&is_string($cookie)&&preg_match('/\A[a-f0-9]{64}\z/D',$cookie)
            &&is_string($name)&&strlen($name)<=64&&is_string($password)&&strlen($password)<=512&&!str_contains($password,"\0")
            &&$auth->canRetryPassword($cookie,$oldCsrf,$now)) {
            if (temporarilyLimited($limits->password($name,$origin,$now))) return;
            $retry=$auth->retryPassword($cookie,$oldCsrf,$name,$password,$now);
            if ($retry!==null) {
                sessionCookie($retry['token']);
                header('Content-Location: /mfa');
                mfaForm($retry['challenge'],$mfa->enrollment($retry['challenge']));
                return;
            }
        }
    }

    if ($method === 'POST') {
        $csrf = $_POST['csrf'] ?? null;
        if ($session === null || !is_string($csrf) || !hash_equals($session['csrf_token'], $csrf)) {
            http_response_code(403);
            if ($path === '/login') {
                // No approved challenge: reject the stale request and show
                // a safe way to load a fresh form. No session mutation here.
                header('Content-Type: text/html; charset=UTF-8');
                $nonce=base64_encode(random_bytes(18));
                header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; style-src 'nonce-$nonce'");
                echo '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                    . '<title>Entre novamente</title>'.authAppearance($nonce)
                    . '<main><h1>Seu formulário expirou</h1><p>Abra a tela de login novamente para continuar com segurança.</p>'
                    . '<p><a href="/login">Voltar ao login</a></p></main></html>';
            } else {
                echo '{"status":"invalid_csrf"}';
            }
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
        $active = $auth->signIn($session, $username, $password, $now, $origin, $cookie);
        if ($active === null) {
            loginForm($session['csrf_token'], true);
            return;
        }
        // Render the second factor in the accepted password response itself.
        // Some browsers replay the POST instead of following a 303. The
        // newly rotated cookie still represents only the pending challenge.
        $pending=$auth->session($active['token'],$now);
        $next=$pending===null?null:$auth->challenge($pending,$now);
        if ($next===null) throw new RuntimeException('Desafio de MFA indisponível.');
        sessionCookie($active['token']);
        header('Content-Location: /mfa');
        mfaForm($next,$mfa->enrollment($next));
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
        if (($_POST['confirm']??null)!=='yes') {
            http_response_code(400); echo '{"status":"confirmation_required"}'; return;
        }
        $codes = $mfa->renewCodes($session, $now, $origin);
        if ($codes === null) {
            http_response_code(401);
            echo '{"status":"session_unavailable"}';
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
        if (($_POST['operation']??null)==='qa.submit') {
            try {
                $action=$_POST['action']??null;$info=\VpsControl\SiteDataJobs::qaInfo();
                if (!$info['enabled']||!in_array($action,['configure','deploy','check','auto-enable','auto-disable','auto-schedule'],true)||(in_array($action,['deploy','check','auto-enable','auto-schedule'],true)&&!$info['configured'])||($action==='configure'&&$info['configured'])) throw new DomainException();
                if ($action==='check') {
                    $job=\VpsControl\SiteDataJobs::qaSubmit(['action'=>'check']);
                    redirectTo('/sites?tab=updates&qa_job='.$job.'&qa_proof='.\VpsControl\SiteDataJobs::qaProof($job,$session));return;
                }
                if (($_POST['confirm']??null)!=='yes') throw new DomainException();
                if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                try {
                    if ($action==='deploy'&&isset($_POST['selection_job'])) {
                        $selection=\VpsControl\SiteDataJobs::qaStatus($_POST['selection_job'],$_POST['selection_proof']??null,$session);
                        if (($selection['latest']??false)!==true||!is_string($_POST['sha']??null)||!hash_equals($selection['sha'],$_POST['sha'])) throw new DomainException();
                        $_POST['sha_confirm']=$selection['sha'];
                    }
                    $params=match($action){'configure'=>\VpsControl\SiteDataJobs::qaConfigureParams($_POST),'auto-enable','auto-disable'=>['action'=>$action],'auto-schedule'=>\VpsControl\SiteDataJobs::qaScheduleParams($_POST),default=>\VpsControl\SiteDataJobs::qaDeployParams($_POST)};
                }
                finally {unset($_POST['github_token']);}
                $job=\VpsControl\SiteDataJobs::qaSubmit($params);
                error_log('VPS Control: QA updater administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$action);
                redirectTo('/sites?tab=updates&qa_job='.$job.'&qa_proof='.\VpsControl\SiteDataJobs::qaProof($job,$session));
            } catch (Throwable) {sitesPage($connection,$session,'Atualização QA recusada ou indisponível.',409);}
            finally {unset($_POST['github_token']);}
            return;
        }
        if (($_POST['operation']??null)==='python.schema') {
            try {
                $action=$_POST['action']??null;
                if (\VpsControl\PanelDatabase::version($connection)!==5) throw new DomainException('Inventário já preparado ou exige revisão.');
                if ($action==='schema-plan') $params=['action'=>'schema-plan'];
                elseif ($action==='schema-apply') {
                    if (($_POST['confirm']??null)!=='yes') throw new DomainException('Confirmação obrigatória.');
                    $selection=\VpsControl\SiteDataJobs::schemaStatus($_POST['selection_job']??null,$_POST['selection_proof']??null,$session);
                    if (($selection['status']??null)!=='done'||!is_array($selection['plan']??null)) throw new DomainException('Plano de migração indisponível.');
                    $params=\VpsControl\SiteDataJobs::schemaApplyParams($selection['plan'],$_POST['approval']??null);
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                } else throw new DomainException('Operação de migração inválida.');
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: schema maintenance administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$params['action']);
                redirectTo('/sites?tab=python&schema_job='.$job.'&schema_proof='.\VpsControl\SiteDataJobs::schemaProof($job,$session).'#python');
            } catch (Throwable $error) {
                sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Manutenção do inventário recusada; confira o plano.'),409);
            }
            return;
        }
        if (($_POST['operation']??null)==='sftp.submit') {
            try {
                $passwordMode=($_POST['action']??null)==='grant-password';
                $recoveryMode=($_POST['action']??null)==='recover-first';
                if ($passwordMode) {
                    if (!is_string($_POST['slug']??null)||($_POST['confirm']??null)!=='yes') throw new DomainException('Confirmação obrigatória.');
                    $site=\VpsControl\SiteInventory::publicationTarget($connection,$_POST['slug']);
                    if (!in_array($site['state'],['reserved','active'],true)) throw new DomainException('A conta do site ainda não foi criada.');
                    \VpsControl\SiteDataJobs::validateSftpPassword($_POST['sftp_password']??null,$_POST['sftp_password_confirm']??null);
                } else {
                    $params=\VpsControl\SiteDataJobs::sftpParams($connection,$_POST);
                    $site=\VpsControl\SiteInventory::publicationTarget($connection,$params['slug']);
                }
                $info=\VpsControl\SiteDataJobs::sftpInfo([$site]);
                if ((!$recoveryMode&&$info===null)||($recoveryMode&&$info!==null)||($passwordMode&&($info['password_available']??null)!==true)) throw new DomainException('SFTP ainda indisponível ou requer revisão.');
                if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                if ($passwordMode) $params=\VpsControl\SiteDataJobs::sftpParams($connection,$_POST);
                if (!hash_equals($site['fingerprint'],$params['fingerprint'])) throw new DomainException('O cadastro do site mudou. Tente novamente.');
                $job=\VpsControl\SiteDataJobs::sftpSubmit($params);
                error_log('VPS Control: SFTP administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$params['action'].' slug='.$params['slug']);
                redirectTo('/sites?tab=sftp&sftp_job='.$job.'&sftp_proof='.\VpsControl\SiteDataJobs::sftpProof($job,$session).'#sftp');
            } catch (Throwable $error) {
                sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Operação SFTP recusada. Confira o estado do serviço.'),409);
            } finally {unset($_POST['public_key'],$_POST['sftp_password'],$_POST['sftp_password_confirm']);}
            return;
        }
        if(($_POST['operation']??null)==='mariadb.tenant'){
            try{
                require_once __DIR__.'/../app/Capacity.php';
                require_once __DIR__.'/../app/ComponentJobs.php';
                if(\VpsControl\Capacity::inventory()['ram']<1800)throw new DomainException('Perfil Lite incompatível com MariaDB. Use SQLite.');
                $action=$_POST['action']??null;
                if($action==='mariadb-tenant-plan')$params=\VpsControl\SiteDataJobs::mariaTenantPlanParams($connection,$_POST['slug']??null);
                elseif($action==='mariadb-tenant-apply'){
                    $overview=\VpsControl\ComponentJobs::overview();
                    if(($overview['available']??false)!==true||$overview['blocked']||$overview['pending_age']!==null)throw new DomainException('Conclua a revisão administrativa.');
                    $v=\VpsControl\SiteDataJobs::mariaStatus($_POST['plan_job']??null,$_POST['plan_proof']??null,$session);
                    $params=\VpsControl\SiteDataJobs::mariaApplyParams($connection,'tenant',$v['plan']??null,$_POST['approval']??null,$_POST['snapshot']??null,$_POST['confirm']??null);
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                }else throw new DomainException();
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: MariaDB administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$action);
                redirectTo('/sites?tab=sqlite&maria_job='.$job.'&maria_proof='.\VpsControl\SiteDataJobs::mariaProof($job,$session).'#maria-tenant');
            }catch(Throwable $error){sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Operação MariaDB recusada ou indisponível.'),409);}
            return;
        }
        if(($_POST['operation']??null)==='backup.site'){
            try {
                require_once __DIR__.'/../app/ComponentJobs.php';
                $action=$_POST['action']??null;
                if($action==='backup-site-plan')$params=\VpsControl\SiteDataJobs::siteBackupPlanParams($connection,$_POST['slug']??null,$_POST['backup_operation']??null,$_POST['mib']??null,$_POST['archive_id']??null);
                elseif($action==='backup-site-list')$params=\VpsControl\SiteDataJobs::siteBackupListParams($connection,$_POST['slug']??null,$_POST['offset']??null);
                elseif($action==='backup-site-apply'){
                    $overview=\VpsControl\ComponentJobs::overview();
                    if(($overview['available']??false)!==true||$overview['blocked']||$overview['pending_age']!==null)throw new DomainException('Conclua a revisão administrativa.');
                    $value=\VpsControl\SiteDataJobs::siteBackupStatus($_POST['plan_job']??null,$_POST['plan_proof']??null,$session);
                    $params=\VpsControl\SiteDataJobs::siteBackupApplyParams($connection,$value['plan']??null,$_POST['approval']??null,$_POST['snapshot']??null,$_POST['confirm']??null);
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                }else throw new DomainException();
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: site backup administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$action);
                redirectTo('/sites?tab=backups&site_backup_job='.$job.'&site_backup_proof='.\VpsControl\SiteDataJobs::siteBackupProof($job,$session).'#site-backup');
            }catch(Throwable $error){sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Pedido de backup recusado ou indisponível.'),409);}
            return;
        }
        if(($_POST['operation']??null)==='redis.site'){
            try {
                require_once __DIR__.'/../app/ComponentJobs.php';
                $action=$_POST['action']??null;
                if($action==='redis-plan')$params=\VpsControl\SiteDataJobs::redisPlanParams($connection,$_POST['slug']??null,$_POST['cache_action']??null);
                elseif($action==='redis-apply'){
                    $overview=\VpsControl\ComponentJobs::overview();
                    if(($overview['available']??false)!==true||$overview['blocked']||$overview['pending_age']!==null)throw new DomainException('Conclua a revisão administrativa.');
                    $value=\VpsControl\SiteDataJobs::redisStatus($_POST['plan_job']??null,$_POST['plan_proof']??null,$session);
                    $params=\VpsControl\SiteDataJobs::redisApplyParams($connection,$value['plan']??null,$_POST['approval']??null,$_POST['snapshot']??null,$_POST['confirm']??null);
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                }else throw new DomainException();
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: Redis administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$action);
                redirectTo('/sites?tab=sqlite&redis_site_job='.$job.'&redis_proof='.\VpsControl\SiteDataJobs::redisProof($job,$session).'#redis-site');
            }catch(Throwable $error){sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Operação Redis recusada ou indisponível.'),409);}
            return;
        }
        if (($_POST['operation']??null)==='python.deploy') {
            try {
                $params=\VpsControl\SiteDataJobs::pythonDeployParams($connection,$_POST);
                if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: Python code deployment administrator='.(int)$session['administrator_id'].' job='.$job.' slug='.$params['slug']);
                redirectTo('/sites?tab=python&deploy_job='.$job.'&deploy_proof='.\VpsControl\SiteDataJobs::hostingProof($job,$session).'#python');
            } catch (Throwable $error) {sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Publicação Python recusada ou indisponível.'),409);}
            finally {unset($_POST['source']);}
            return;
        }
        if (($_POST['operation']??null)==='hosting.submit') {
            try {
                $action=$_POST['action']??null;
                $configure=in_array($action,['dns-configure','dns-zone-configure','dns-zone-enable'],true);
                if (!$configure) {
                    if ($action==='remove') $params=\VpsControl\SiteDataJobs::removalParams($connection,$_POST);
                    elseif ($action==='remove-resume') $params=\VpsControl\SiteDataJobs::removalResumeParams($connection,$_POST);
                    else {
                        if ($action!=='publish'||!is_string($_POST['slug']??null)) throw new DomainException();
                        $params=\VpsControl\SiteDataJobs::publicationParams($connection,$_POST['slug'],false);
                    }
                }
                if (!in_array($action,['remove','remove-resume'],true)&&($_POST['confirm']??null)!=='yes') throw new DomainException();
                if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                if ($configure) {
                    try { $params=$action==='dns-configure'?\VpsControl\SiteDataJobs::hostingParams($connection,$_POST):\VpsControl\SiteDataJobs::zoneParams($_POST); }
                    finally { unset($_POST['api_token']); }
                }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: hosting administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$params['action'].' slug='.($params['slug']??'zone'));
                redirectTo('/sites?tab='.($configure?'cloudflare':'sites').'&hosting_job='.$job.'&hosting_proof='.\VpsControl\SiteDataJobs::hostingProof($job,$session).'#hospedagem');
            } catch (Throwable $error) {
                sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Operação de hospedagem indisponível. Tente novamente após a atualização.'),409);
            } finally { unset($_POST['api_token']); }
            return;
        }
        if (($_POST['operation']??null)==='php.profile') {
            try {
                $p=\VpsControl\SiteDataJobs::phpProfileParams($connection,$_POST);
                if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($p);
                error_log('VPS Control: PHP profile administrator='.(int)$session['administrator_id'].' job='.$job.' slug='.$p['slug'].' workers='.$p['workers']);
                redirectTo('/sites?tab=logs&profile_job='.$job.'&profile_proof='.\VpsControl\SiteDataJobs::hostingProof($job,$session).'#dados');
            } catch (Throwable $error) {
                sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Ajuste PHP indisponível. Confira o estado do site e a capacidade.'),409);
            }
            return;
        }
        if (($_POST['operation']??null)==='logs.enable') {
            try {
                $p=\VpsControl\SiteDataJobs::logEnableParams($connection,$_POST);
                if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($p);
                error_log('VPS Control: logs administrator='.(int)$session['administrator_id'].' job='.$job);
                redirectTo('/sites?tab=logs&logs_job='.$job.'&logs_proof='.\VpsControl\SiteDataJobs::hostingProof($job,$session).'#dados');
            } catch (Throwable $error) {
                sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Ativação de logs indisponível. Confira o estado do site.'),409);
            }
            return;
        }
        if (($_POST['operation']??null)==='data.submit') {
            try {
                $p=\VpsControl\SiteDataJobs::fromPost($connection,$_POST);
                if (!\VpsControl\SiteDataJobs::readOnly($p)) {
                    if (($_POST['confirm']??null)!=='yes') throw new DomainException();
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                }
                $job=\VpsControl\SiteDataJobs::submit($p);
                error_log('VPS Control: site data administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$p['kind'].'.'.$p['action']);
                redirectTo('/sites?tab='.$p['kind'].'&data_job='.$job.'&proof='.\VpsControl\SiteDataJobs::proof($job,$session).'#dados');
            } catch (Throwable $error) {
                sitesPage($connection,$session,\VpsControl\SiteDataJobs::userError($error,'Operação de dados indisponível. Tente novamente após a atualização.'),409);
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
            if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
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
                redirectTo('/sites?tab=domains');
            } catch (DomainException|PDOException $error) { sitesPage($connection,$session,'Domínio inválido, duplicado ou site não é rascunho.',409); }
            return;
        }
        if (!in_array($_POST['operation']??null,[null,'site.add'],true)) { http_response_code(400); return; }
        $slug = $_POST['slug'] ?? '';
        $domain = $_POST['domain'] ?? null;
        $prefixMode=array_key_exists('prefix',$_POST)||array_key_exists('parent_domain',$_POST);
        if (!is_string($slug) || (!$prefixMode&&!is_string($domain))) {
            sitesPage($connection, $session, 'Dados inválidos.', 400);
            return;
        }
        try {
            $visibility=$_POST['visibility']??'local';
            $type=$_POST['site_type']??'domain';
            if (!in_array($visibility,['local','public'],true)||!in_array($type,['domain','subdomain'],true)) throw new DomainException();
            if ($prefixMode) {
                if ($type!=='subdomain'||$visibility!=='public'||($domain!==null&&$domain!=='')) throw new DomainException();
                $bases=SiteInventory::subdomainBases(\VpsControl\SiteDataJobs::cloudflareZones());
                $domain=SiteInventory::subdomain($_POST['prefix']??null,$_POST['parent_domain']??null,$bases);
            } else {
                $domain=strtolower(trim($domain));
                if ($type==='subdomain' && count(explode('.',$domain))<3) throw new DomainException();
            }
            if (trim($slug)==='') $slug=SiteInventory::suggestSlug($connection,$domain,$visibility==='local');
            SiteInventory::slug($slug);SiteInventory::domain($domain,$visibility==='local');
            $runtime=SiteInventory::runtime($_POST['runtime']??'php');
            if ($runtime!=='php'&&!\VpsControl\SiteDataJobs::pythonAvailable($connection)) {
                sitesPage($connection,$session,'Python ainda não homologado. Prepare os componentes e o inventário primeiro.',409);return;
            }
            if (($_POST['confirm']??null)!=='yes') {
                sitesPage($connection,$session,'Confirme a criacao e publicacao do site.',400);return;
            }
            if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
            SiteInventory::register($connection, $slug, $domain, $visibility==='local', (int) $session['administrator_id'], $now,$runtime);
        } catch (DomainException) {
            sitesPage($connection, $session, $prefixMode?'Subdomínio inválido ou zona Cloudflare não autorizada. Verifique o nome e a zona.':'Endereço ou nome interno inválido. Informe o domínio completo, sem https://.', 400);
            return;
        } catch (PDOException $error) {
            if (($error->errorInfo[0] ?? '') !== '23000') {
                throw $error;
            }
            sitesPage($connection, $session, 'Identificador ou domínio já cadastrado.', 409);
            return;
        }
        try {
            $params=\VpsControl\SiteDataJobs::publicationParams($connection,$slug,true);
            $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
            error_log('VPS Control: hosting administrator='.(int)$session['administrator_id'].' job='.$job.' action=publish slug='.$slug);
            redirectTo('/sites?tab=sites&hosting_job='.$job.'&hosting_proof='.\VpsControl\SiteDataJobs::hostingProof($job,$session).'#hospedagem');
        } catch (Throwable) {
            // The inventory record is preserved if the worker is unavailable.
            sitesPage($connection,$session,'Site cadastrado. Publicação ainda não iniciada; use Tentar novamente.',409);
        }
        return;
    }

    if($path==='/admin'&&$method==='GET'&&isset($_GET['maria_status'])){
        require_once __DIR__.'/../app/SiteDataJobs.php';
        header('Content-Type: application/json; charset=UTF-8');header('Cache-Control: no-store');
        try{$v=\VpsControl\SiteDataJobs::mariaStatus($_GET['maria_status'],$_GET['proof']??null,$session);echo json_encode(['status'=>$v['status']],JSON_THROW_ON_ERROR);}
        catch(Throwable){http_response_code(400);echo '{"status":"unknown"}';}
        return;
    }

    if ($path==='/admin' && $method==='GET' && isset($_GET['backup_status'])) {
        require_once __DIR__.'/../app/SiteDataJobs.php';
        header('Content-Type: application/json; charset=UTF-8');header('Cache-Control: no-store');
        try {$value=\VpsControl\SiteDataJobs::backupStatus($_GET['backup_status'],$_GET['proof']??null,$session);echo json_encode(['status'=>$value['status']],JSON_THROW_ON_ERROR);}
        catch(Throwable){http_response_code(400);echo '{"status":"unknown"}';}
        return;
    }

    if ($path==='/admin' && $method==='GET' && isset($_GET['redis_status'])) {
        require_once __DIR__.'/../app/SiteDataJobs.php';
        header('Content-Type: application/json; charset=UTF-8');header('Cache-Control: no-store');
        try {$value=\VpsControl\SiteDataJobs::redisStatus($_GET['redis_status'],$_GET['proof']??null,$session);echo json_encode(['status'=>$value['status']],JSON_THROW_ON_ERROR);}
        catch (Throwable) {http_response_code(400);echo '{"status":"unknown"}';}
        return;
    }

    if ($path==='/admin' && $method==='GET' && isset($_GET['timezone_status'])) {
        require_once __DIR__.'/../app/SiteDataJobs.php';
        header('Content-Type: application/json; charset=UTF-8');
        header('Cache-Control: no-store');
        try {$value=\VpsControl\SiteDataJobs::timezoneStatus($_GET['timezone_status'],$_GET['proof']??null,$session);echo json_encode(['status'=>$value['status']],JSON_THROW_ON_ERROR);}
        catch (Throwable) {http_response_code(400);echo '{"status":"unknown"}';}
        return;
    }

    if ($path==='/admin' && $method==='GET' && isset($_GET['maintenance_status'])) {
        require_once __DIR__.'/../app/ComponentJobs.php';
        header('Content-Type: application/json; charset=UTF-8');
        header('Cache-Control: no-store');
        try {
            $value=\VpsControl\ComponentJobs::maintenanceStatus($_GET['maintenance_status'],$_GET['proof']??null,$session);
            echo json_encode(['status'=>$value['status']],JSON_THROW_ON_ERROR);
        } catch (Throwable) {http_response_code(400);echo '{"status":"unknown"}';}
        return;
    }

    if ($path==='/admin' && $method==='POST') {
        require_once __DIR__.'/../app/ComponentJobs.php';
        $operation=$_POST['operation']??null;
        if(in_array($operation,['mariadb.host-status','mariadb.host-plan','mariadb.host-apply'],true)){
            require_once __DIR__.'/../app/SiteDataJobs.php';
            require_once __DIR__.'/../app/Capacity.php';
            try{
                if(\VpsControl\Capacity::inventory()['ram']<1800)throw new DomainException('Perfil Lite incompatível com MariaDB.');
                if($operation==='mariadb.host-status')$params=['action'=>'mariadb-host-status'];
                elseif($operation==='mariadb.host-plan')$params=['action'=>'mariadb-host-plan'];
                else{
                    $overview=\VpsControl\ComponentJobs::overview();
                    if(($overview['available']??false)!==true||$overview['blocked']||$overview['pending_age']!==null)throw new DomainException();
                    $v=\VpsControl\SiteDataJobs::mariaStatus($_POST['plan_job']??null,$_POST['plan_proof']??null,$session);
                    $params=\VpsControl\SiteDataJobs::mariaApplyParams(null,'host',$v['plan']??null,$_POST['approval']??null,$_POST['snapshot']??null,$_POST['confirm']??null);
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: MariaDB administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$params['action']);
                redirectTo('/admin?maria_job='.$job.'&proof='.\VpsControl\SiteDataJobs::mariaProof($job,$session).'#mariadb');
            }catch(Throwable){redirectTo('/admin?maria_error=1#mariadb');}
            return;
        }
        if($operation==='backup.status'){
            require_once __DIR__.'/../app/SiteDataJobs.php';
            try {$job=\VpsControl\SiteDataJobs::hostingSubmit(['action'=>'backup-status']);
                redirectTo('/admin?backup_job='.$job.'&proof='.\VpsControl\SiteDataJobs::backupProof($job,$session).'#backups');
            }catch(Throwable){redirectTo('/admin?backup_error=1#backups');}
            return;
        }
        if (in_array($operation,['redis.status','redis.smoke'],true)) {
            require_once __DIR__.'/../app/SiteDataJobs.php';
            try {
                if($operation==='redis.status') $params=['action'=>'redis-status'];
                else {
                    $overview=\VpsControl\ComponentJobs::overview();
                    if (($overview['available']??false)!==true||$overview['blocked']||$overview['pending_age']!==null
                        ||($_POST['snapshot']??null)!=='yes'||($_POST['confirm']??null)!=='yes') throw new DomainException();
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                    $params=['action'=>'redis-smoke','snapshot'=>true];
                }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: redis administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$params['action']);
                redirectTo('/admin?redis_job='.$job.'&proof='.\VpsControl\SiteDataJobs::redisProof($job,$session).'#redis-qa');
            } catch (Throwable) {redirectTo('/admin?redis_error=1#redis-qa');}
            return;
        }
        if (in_array($operation,['timezone.plan','timezone.apply'],true)) {
            require_once __DIR__.'/../app/SiteDataJobs.php';
            try {
                if ($operation==='timezone.plan') $params=['action'=>'timezone-plan'];
                else {
                    $overview=\VpsControl\ComponentJobs::overview();
                    if (($overview['available']??false)!==true||$overview['blocked']||$overview['pending_age']!==null) throw new DomainException();
                    $value=\VpsControl\SiteDataJobs::timezoneStatus($_POST['plan_job']??null,$_POST['plan_proof']??null,$session);
                    $params=\VpsControl\SiteDataJobs::timezoneApplyParams($value['plan']??null,$_POST['approval']??null,$_POST['snapshot']??null,$_POST['confirm']??null);
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                }
                $job=\VpsControl\SiteDataJobs::hostingSubmit($params);
                error_log('VPS Control: timezone administrator='.(int)$session['administrator_id'].' job='.$job.' action='.$params['action']);
                redirectTo('/admin?timezone_job='.$job.'&proof='.\VpsControl\SiteDataJobs::timezoneProof($job,$session).'#timezone');
            } catch (Throwable) {redirectTo('/admin?timezone_error=1#timezone');}
            return;
        }
        if (in_array($operation,['components.maintenance-plan','components.maintenance-apply','components.sftp-smoke','components.python-smoke',
            'components.review-plan','components.review-apply'],true)) {
            try {
                if (!in_array($operation,['components.review-plan','components.review-apply'],true)) {
                    $componentOverview=\VpsControl\ComponentJobs::overview();
                    if (($componentOverview['available']??false)!==true||$componentOverview['blocked']||$componentOverview['pending_age']!==null) throw new DomainException();
                }
                if ($operation==='components.maintenance-plan') {
                    $job=\VpsControl\ComponentJobs::maintenancePlan($_POST['component']??null);
                } elseif ($operation==='components.review-plan') {
                    $job=\VpsControl\ComponentJobs::reviewPlan();
                } elseif ($operation==='components.review-apply') {
                    $value=\VpsControl\ComponentJobs::maintenanceStatus($_POST['plan_job']??null,$_POST['plan_proof']??null,$session);
                    $plan=$value['review']??null;$approval=$_POST['approval']??null;
                    if (($value['status']??null)!=='review-plan'||!\VpsControl\ComponentJobs::validReview($plan)||!$plan['safe']
                        ||!is_string($approval)||!hash_equals($plan['approval'],$approval)||($_POST['snapshot']??null)!=='yes') throw new DomainException();
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                    $job=\VpsControl\ComponentJobs::reviewApply($plan,$approval,$_POST['snapshot']);
                    error_log('VPS Control: component review administrator='.(int)$session['administrator_id'].' job='.$job);
                } elseif ($operation==='components.maintenance-apply') {
                    $value=\VpsControl\ComponentJobs::maintenanceStatus($_POST['plan_job']??null,$_POST['plan_proof']??null,$session);
                    $plan=$value['plan']??null;$approval=$_POST['approval']??null;
                    if (($value['status']??null)!=='plan'||!\VpsControl\ComponentJobs::validPlan($plan)
                        ||!is_string($approval)||!hash_equals($plan['approval'],$approval)||($_POST['snapshot']??null)!=='yes') {
                        throw new DomainException('Plano ou snapshot inválido');
                    }
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                    $job=\VpsControl\ComponentJobs::maintenanceApply($plan,$approval,$_POST['snapshot']);
                    error_log('VPS Control: dependency maintenance administrator='.(int)$session['administrator_id'].' job='.$job);
                } else {
                    if (($_POST['snapshot']??null)!=='yes'||($_POST['confirm']??null)!=='yes') throw new DomainException();
                    if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
                    $job=$operation==='components.sftp-smoke'
                        ?\VpsControl\ComponentJobs::sftpSmoke($_POST['snapshot'],$_POST['confirm'])
                        :\VpsControl\ComponentJobs::pythonSmoke($_POST['snapshot'],$_POST['confirm']);
                    error_log('VPS Control: runtime loopback smoke administrator='.(int)$session['administrator_id'].' job='.$job);
                }
                redirectTo('/admin?maintenance_job='.$job.'&proof='.\VpsControl\ComponentJobs::proof($job,$session).'#maintenance-result');
            } catch (Throwable) {
                redirectTo('/admin?maintenance_error=1#maintenance-error');
            }
            return;
        }
        if (($_POST['operation']??null)!=='components.prepare' ||
            !\VpsControl\ComponentJobs::allowed($_POST['component']??null) || ($_POST['confirm']??null)!=='yes') {
            http_response_code(400); return;
        }
        if (!$mfa->authorizeOperation($session,$now)) { redirectTo('/login'); return; }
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
