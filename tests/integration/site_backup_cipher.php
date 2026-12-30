<?php
declare(strict_types=1);
require_once __DIR__.'/../../src/app/SiteBackupCipher.php';

use VpsControl\SiteBackupCipher;

function fixture(string $data = '') {
    $stream = fopen('php://memory', 'w+b');
    if ($stream === false || fwrite($stream, $data) !== strlen($data)) throw new RuntimeException('fixture');
    rewind($stream);
    return $stream;
}

function check(bool $ok): void {
    if (!$ok) throw new RuntimeException('cipher fixture failed');
}
function refusal(callable $callback): void {
    try {$callback();} catch (RuntimeException $e) {return;}
    throw new RuntimeException('cipher accepted invalid input');
}

$key = random_bytes(32);
$context = hash('sha256','synthetic-site-identity',true);
$encoded = fixture();
$data = random_bytes(65536 * 2 + 16);
check(SiteBackupCipher::encrypt(fixture($data), $encoded, $key, $context) === strlen($data));
rewind($encoded); $bytes = stream_get_contents($encoded);
$restored = fixture();
check(SiteBackupCipher::decrypt(fixture($bytes), $restored, $key, $context) === strlen($data));
rewind($restored); check(stream_get_contents($restored) === $data);
check(SiteBackupCipher::decrypt(fixture($bytes), null, $key, $context) === strlen($data));
refusal(fn() => SiteBackupCipher::decrypt(fixture($bytes), null, random_bytes(32), $context));
refusal(fn() => SiteBackupCipher::decrypt(fixture($bytes), null, $key, hash('sha256','other-site',true)));
refusal(fn() => SiteBackupCipher::decrypt(fixture(substr($bytes,0,-1)), null, $key, $context));
refusal(fn() => SiteBackupCipher::decrypt(fixture($bytes.'x'), null, $key, $context));
$bad = $bytes; $bad[80] = chr(ord($bad[80]) ^ 1);
refusal(fn() => SiteBackupCipher::decrypt(fixture($bad), null, $key, $context));
refusal(fn() => SiteBackupCipher::encrypt(fixture(), fixture(), $key, $context));
echo "OK authenticated bounded site encryption, wrong key/site, truncation, tamper and trailing data refusal.\n";
