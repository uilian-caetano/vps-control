<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

$path = explode('?', $_SERVER['REQUEST_URI'] ?? '', 2)[0];
$method = $_SERVER['REQUEST_METHOD'] ?? '';
if ($path === '/healthz') {
    if (!in_array($method, ['GET', 'HEAD'], true)) {
        http_response_code(405);
        header('Allow: GET, HEAD');
        echo '{"status":"method_not_allowed"}';
        return;
    }
    if ($method === 'GET') {
        echo '{"status":"ok"}';
    }
    return;
}

if (!in_array($path, ['/login', '/admin', '/logout', '/sessions/revoke-others'], true)) {
    http_response_code(404);
    echo '{"status":"not_found"}';
    return;
}

require_once __DIR__ . '/../app/AdministratorBootstrap.php';
require_once __DIR__ . '/../app/Authentication.php';
require_once __DIR__ . '/../routes/auth.php';

try {
    authRequest($path, $method);
} catch (Throwable $error) {
    error_log('VPS Control: operação de autenticação indisponível');
    http_response_code(503);
    header('Content-Type: application/json; charset=utf-8');
    echo '{"status":"unavailable"}';
}
