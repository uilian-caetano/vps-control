<?php
declare(strict_types=1);

require_once __DIR__.'/../app/SiteBackupCipher.php';

use VpsControl\SiteBackupCipher;

// The future dedicated backup worker opens a private key descriptor (FD 3),
// pipes a verified site archive on stdin and stages output on stdout.
// This CLI never receives a path, credential in argv/environment, or command.
ini_set('display_errors', 'stderr');
ini_set('log_errors', '0');
error_reporting(0);
$key = null;
$status = 0;
try {
    if (PHP_SAPI !== 'cli' || !function_exists('posix_geteuid') || posix_geteuid() <= 0
        || $argc !== 3 || !in_array($argv[1], ['encrypt','verify','decode-stage'], true)
        || preg_match('/^[a-f0-9]{64}$/D', $argv[2]) !== 1 || !extension_loaded('sodium')) {
        throw new RuntimeException('invalid request');
    }
    $context = hex2bin($argv[2]);
    $credential = fopen('php://fd/3', 'rb');
    if ($credential === false) throw new RuntimeException('missing credential');
    try {
        $key = stream_get_contents($credential, 33);
        if (!is_string($key) || strlen($key) !== SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_KEYBYTES
            || fread($credential, 1) !== '' || !feof($credential)) {
            throw new RuntimeException('invalid credential');
        }
    } finally {
        fclose($credential);
    }
    if ($argv[1] === 'encrypt') {
        SiteBackupCipher::encrypt(STDIN, STDOUT, $key, $context);
    } else {
        SiteBackupCipher::decrypt(STDIN, $argv[1] === 'verify' ? null : STDOUT, $key, $context);
    }
    if ($argv[1] !== 'verify' && !fflush(STDOUT)) throw new RuntimeException('output failed');
} catch (Throwable $failure) {
    // Never emit plaintext, keys, paths or exception content on stderr.
    fwrite(STDERR, "Envelope de backup de site recusado.\n");
    $status = 1;
} finally {
    if (is_string($key)) sodium_memzero($key);
}
exit($status);
