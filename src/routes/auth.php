<?php
declare(strict_types=1);

use VpsControl\Authentication;
use VpsControl\PanelDatabase;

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
</main></html>
HTML;
}

function authRequest(string $path, string $method): void
{
    if (($_SERVER['HTTPS'] ?? '') !== 'on') {
        http_response_code(403);
        echo '{"status":"https_required"}';
        return;
    }

    $methods = ['/login' => ['GET', 'POST'], '/admin' => ['GET'], '/logout' => ['POST'], '/sessions/revoke-others' => ['POST']];
    if (!in_array($method, $methods[$path], true)) {
        http_response_code(405);
        header('Allow: ' . implode(', ', $methods[$path]));
        return;
    }
    header("Content-Security-Policy: default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
    header('Referrer-Policy: no-referrer');

    $database = getenv('VPS_CONTROL_DATABASE', true);
    if (!is_string($database) || $database === '') {
        throw new RuntimeException('Caminho do banco não configurado.');
    }

    $auth = new Authentication(PanelDatabase::open($database));
    $now = time();
    $cookie = $_COOKIE['__Host-vps_control_session'] ?? null;
    $session = $auth->session(is_string($cookie) ? $cookie : null, $now);
    $signedIn = $session !== null && $session['administrator_id'] !== null;

    if ($method === 'POST') {
        $csrf = $_POST['csrf'] ?? null;
        if ($session === null || !is_string($csrf) || !hash_equals($session['csrf_token'], $csrf)) {
            http_response_code(403);
            echo '{"status":"invalid_csrf"}';
            return;
        }
    }

    if ($path === '/login') {
        if ($signedIn) {
            redirectTo('/admin');
            return;
        }
        if ($method === 'GET') {
            if ($session === null) {
                $session = $auth->startAnonymous($now);
                sessionCookie($session['token']);
            }
            loginForm($session['csrf_token']);
            return;
        }

        $username = $_POST['username'] ?? null;
        $password = $_POST['password'] ?? null;
        $active = is_string($username) && is_string($password) && strlen($username) <= 64
            && strlen($password) <= 512 && !str_contains($password, "\0")
            ? $auth->signIn($session, $username, $password, $now)
            : null;
        if ($active === null) {
            loginForm($session['csrf_token'], true);
            return;
        }
        sessionCookie($active['token']);
        redirectTo('/admin');
        return;
    }

    if (!$signedIn) {
        redirectTo('/login');
        return;
    }
    if ($path === '/logout') {
        $auth->revoke($session);
        sessionCookie('', $now - 3600);
        redirectTo('/login');
        return;
    }
    if (!$auth->touch($session, $now)) {
        redirectTo('/login');
        return;
    }

    if ($path === '/sessions/revoke-others') {
        $auth->revokeOtherSessions($session);
        redirectTo('/admin');
        return;
    }

    adminPage($session);
}
