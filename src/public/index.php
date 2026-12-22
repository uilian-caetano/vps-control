<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

$path = explode('?', $_SERVER['REQUEST_URI'] ?? '', 2)[0];
$method = $_SERVER['REQUEST_METHOD'] ?? '';
if ($path !== '/healthz') {
    http_response_code(404);
    echo '{"status":"not_found"}';
    return;
}
if (!in_array($method, ['GET', 'HEAD'], true)) {
    http_response_code(405);
    header('Allow: GET, HEAD');
    echo '{"status":"method_not_allowed"}';
    return;
}

if ($method === 'GET') {
    echo '{"status":"ok"}';
}
