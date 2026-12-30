<?php
declare(strict_types=1);

namespace VpsControl;

use RuntimeException;

/**
 * Bounded authenticated envelope for a separately verified site ZIP.
 * Key must be distinct from the panel backup key; access and publication are
 * responsibilities of the future dedicated backup worker, not this class.
 * Input/output are private streams; never publish partially decoded output.
 * The expected context is a trusted 32-byte digest of the exact site identity.
 */
final class SiteBackupCipher
{
    private const MAGIC = "CDNS-SITE-1\0";
    private const CHUNK = 65536;
    private const LIMIT = 276824064; // 256 MiB payload + 8 MiB bounded ZIP overhead
    private const OVERHEAD = 17;

    private static function require(bool $condition): void
    {
        if (!$condition) throw new RuntimeException('Envelope de backup de site inválido ou incompleto.');
    }

    private static function arguments($in, $out, string $key, string $context): void
    {
        self::require(PHP_SAPI === 'cli' && extension_loaded('sodium')
            && is_resource($in) && ($out === null || (is_resource($out) && $in !== $out))
            && strlen($key) === SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_KEYBYTES
            && strlen($context) === 32);
    }

    /** Read a full chunk or the shorter terminal chunk from a blocking stream. */
    private static function read($in, int $wanted): string
    {
        $value = '';
        while (strlen($value) < $wanted && !feof($in)) {
            $part = fread($in, $wanted - strlen($value));
            self::require($part !== false && ($part !== '' || feof($in)));
            $value .= $part;
        }
        return $value;
    }

    private static function write($out, string $data): void
    {
        if ($out === null) return; // authenticated verification without plaintext output
        $offset = 0;
        $length = strlen($data);
        while ($offset < $length) {
            $count = fwrite($out, substr($data, $offset));
            self::require(is_int($count) && $count > 0);
            $offset += $count;
        }
    }

    public static function encrypt($in, $out, string $key, string $context): int
    {
        self::arguments($in, $out, $key, $context);
        self::require($out !== null);
        [$state, $header] = sodium_crypto_secretstream_xchacha20poly1305_init_push($key);
        $ad = self::MAGIC.$context;
        $total = 0;
        try {
            self::write($out, self::MAGIC.$header);
            // Canonical data frames are full except at EOF; the final frame
            // is always empty. This bounds the count as well as total bytes.
            do {
                $data = self::read($in, self::CHUNK);
                $length = strlen($data);
                if ($length === 0) break;
                $total += $length;
                self::require($total <= self::LIMIT);
                $frame = sodium_crypto_secretstream_xchacha20poly1305_push(
                    $state, $data, $ad, SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_MESSAGE);
                self::write($out, pack('N', strlen($frame)).$frame);
            } while (!feof($in));
            self::require(feof($in) && $total > 0);
            $frame = sodium_crypto_secretstream_xchacha20poly1305_push(
                $state, '', $ad, SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL);
            self::write($out, pack('N', strlen($frame)).$frame);
            return $total;
        } finally {
            sodium_memzero($state);
        }
    }

    /**
     * Verify or decode to a temporary private sink; only successful return
     * authenticates the entire input. A caller must discard partial output
     * after any error, and verify the ZIP manifest before any publication.
     */
    public static function decrypt($in, $out, string $key, string $context): int
    {
        self::arguments($in, $out, $key, $context);
        self::require(self::read($in, strlen(self::MAGIC)) === self::MAGIC);
        $header = self::read($in, SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_HEADERBYTES);
        self::require(strlen($header) === SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_HEADERBYTES);
        $state = sodium_crypto_secretstream_xchacha20poly1305_init_pull($header, $key);
        $ad = self::MAGIC.$context;
        $total = 0;
        $short = false;
        try {
            while (true) {
                $prefix = self::read($in, 4);
                self::require(strlen($prefix) === 4);
                $length = unpack('N', $prefix)[1];
                self::require($length >= self::OVERHEAD && $length <= self::CHUNK + self::OVERHEAD);
                $frame = self::read($in, $length);
                self::require(strlen($frame) === $length);
                $result = sodium_crypto_secretstream_xchacha20poly1305_pull($state, $frame, $ad);
                self::require($result !== false);
                [$data, $tag] = $result;
                if ($tag === SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL) {
                    self::require($data === '' && $total > 0 && self::read($in,1) === '' && feof($in));
                    return $total;
                }
                $count = strlen($data);
                self::require($tag === SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_MESSAGE
                    && !$short && $count > 0 && $total + $count <= self::LIMIT);
                $short = $count < self::CHUNK;
                $total += $count;
                self::write($out, $data);
            }
        } finally {
            sodium_memzero($state);
        }
    }
}
