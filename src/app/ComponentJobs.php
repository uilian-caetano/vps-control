<?php
declare(strict_types=1);
namespace VpsControl;

require_once __DIR__.'/Capacity.php';

final class ComponentJobs
{
    public static function allowed(mixed $component): bool
    {
        return in_array($component,['python','mariadb','redis','certbot'],true);
    }

    public static function prepare(mixed $component): string
    {
        if (!self::allowed($component)) throw new \DomainException('Componente não disponível');
        if (Capacity::additions(Capacity::inventory(), [$component])['bloqueios']) {
            throw new \DomainException('Capacidade insuficiente');
        }
        return self::request('components.prepare', ['component'=>$component]);
    }

    public static function status(mixed $id): string
    {
        if (!is_string($id) || !preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$id)) {
            throw new \DomainException('Protocolo inválido');
        }
        return self::request('components.status', ['id'=>$id]);
    }

    private static function request(string $operation, array $params): string
    {
        $socket=@stream_socket_client('unix:///run/vps-control/agent.sock',$errno,$error,0.5);
        if (!$socket) throw new \RuntimeException('Agente indisponível');
        try {
            stream_set_timeout($socket,2);
            $id=implode('-',array_map(static fn($n)=>bin2hex(random_bytes($n)),[4,2,2,2,6]));
            $frame=json_encode(['version'=>1,'request_id'=>$id,'operation'=>$operation,'params'=>$params],JSON_THROW_ON_ERROR)."\n";
            if (fwrite($socket,$frame)!==strlen($frame)) throw new \RuntimeException();
            $reply=json_decode((string)fgets($socket,8193),true,8);
            if (($reply['version']??null)!==1 || ($reply['request_id']??null)!==$id ||
                ($reply['ok']??false)!==true) throw new \RuntimeException();
            $status=$reply['result']['status']??null;
            if ($operation==='components.prepare') {
                if ($status!=='queued' || ($reply['result']['request_id']??null)!==$id) throw new \RuntimeException();
                return $id;
            }
            if (!in_array($status,['queued','running','prepared','refused','review','unknown'],true)) throw new \RuntimeException();
            return $status;
        } finally { fclose($socket); }
    }
}
