<?php
declare(strict_types=1);

use VpsControl\Authentication;
use VpsControl\AttemptLimiter;
use VpsControl\Mfa;
use VpsControl\PanelDatabase;

const AUTH_METHODS = [
    '/login' => ['GET', 'POST'], '/mfa' => ['GET', 'POST'], '/admin' => ['GET'],
    '/logout' => ['POST'], '/sessions/revoke-others' => ['POST'], '/recovery/codes' => ['POST'],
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

function loginForm(string $csrf, bool $failed = false): void
{
    header('Content-Type: text/html; charset=UTF-8');
    if ($failed) {
        http_response_code(401);
    }
    $token = html($csrf);
    $message = $failed ? '<p role="alert">Usuário ou senha incorretos.</p>' : '';
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Entrar no VPS Control</title>
<main><h1>Entrar no VPS Control</h1>
$message
<form method="post" action="/login">
<input type="hidden" name="csrf" value="$token">
<p><label>Usuário <input name="username" autocomplete="username" required maxlength="64"></label></p>
<p><label>Senha <input type="password" name="password" autocomplete="current-password" required></label></p>
<button>Entrar</button>
</form></main></html>
HTML;
}

function adminPage(array $session): void
{
    header('Content-Type: text/html; charset=UTF-8');
    $name = html($session['username']);
    $token = html($session['csrf_token']);
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Administração do VPS Control</title>
<main><h1>Administração do VPS Control</h1>
<p>Sessão ativa para $name.</p>
<form method="post" action="/logout"><input type="hidden" name="csrf" value="$token"><button>Sair</button></form>
<form method="post" action="/sessions/revoke-others"><input type="hidden" name="csrf" value="$token"><button>Encerrar outras sessões</button></form>
<form method="post" action="/recovery/codes"><input type="hidden" name="csrf" value="$token">
<p><label>Código atual do autenticador <input name="code" inputmode="numeric" required maxlength="6" pattern="[0-9]{6}"></label></p>
<button>Substituir códigos de recuperação</button></form>
</main></html>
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
        $setup = "<p>Adicione uma conta por chave manual no aplicativo autenticador. Selecione TOTP, 6 dígitos e 30 segundos.</p>"
            . "<p>Chave <code id=\"totp-secret\">$seed</code></p>";
    }
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>$title</title><main><h1>$title</h1>
$message
$setup
<form method="post" action="/mfa">
<input type="hidden" name="csrf" value="$csrf"><input type="hidden" name="factor" value="totp">
<p><label>Código do autenticador <input name="code" inputmode="numeric" required pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code"></label></p>
<button>Confirmar</button></form>
$recovery
<form method="post" action="/logout"><input type="hidden" name="csrf" value="$csrf"><button>Cancelar</button></form>
</main></html>
HTML;
}

function recoveryCodesPage(array $codes): void
{
    header('Content-Type: text/html; charset=UTF-8');
    $list = '';
    foreach ($codes as $code) {
        $list .= '<li><code>' . html($code) . '</code></li>';
    }
    echo <<<HTML
<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Códigos de recuperação</title><main><h1>Códigos de recuperação</h1>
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
    if (PanelDatabase::version($connection) !== 4) {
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
    if (!$auth->touch($session, $now)) {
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

    adminPage($session);
}
