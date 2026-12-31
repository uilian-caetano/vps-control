<?php
declare(strict_types=1);

namespace VpsControl;

/** Convert only display timestamps. Storage, audit and expiry arithmetic stay UTC. */
final class DisplayTime
{
    public const ZONE = 'America/Sao_Paulo';

    public static function format(string $format, int $timestamp): string
    {
        static $zone = null;
        $zone ??= new \DateTimeZone(self::ZONE);
        return (new \DateTimeImmutable('@' . $timestamp))->setTimezone($zone)->format($format);
    }
}
