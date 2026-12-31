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

require_once __DIR__ . '/../routes/auth.php';
if (!isset(AUTH_METHODS[$path])) {
    http_response_code(404);
    echo '{"status":"not_found"}';
    return;
}

require_once __DIR__ . '/../app/AdministratorBootstrap.php';
require_once __DIR__ . '/../app/Authentication.php';

try {
    authRequest($path, $method);
} catch (Throwable $error) {
    // Fixed categories aid diagnosis without logging SQL, paths, secrets, or raw exception text.
    $reason = match (true) {
        $error instanceof PDOException && in_array((int)($error->errorInfo[1] ?? 0),[5,6],true) => 'sqlite-busy',
        $error instanceof PDOException => 'sqlite',
        $error instanceof DomainException => 'validation',
        default => 'internal',
    };
    error_log('VPS Control: operação de autenticação indisponível · '.$reason);
    http_response_code(503);
    header('Content-Type: application/json; charset=utf-8');
    echo '{"status":"unavailable"}';
}
