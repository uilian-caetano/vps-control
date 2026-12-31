<?php
declare(strict_types=1);
namespace VpsControl;
final class PythonActivation
{
    public static function submit(\PDO $db, mixed $slug): string
    {
        if (!is_string($slug)) throw new \DomainException();
        SiteInventory::slug($slug);
        $q=$db->prepare('SELECT id FROM sites WHERE slug=?');
        $q->execute([$slug]);
        if (!$q->fetchColumn()) throw new \DomainException();
        return self::request('python.activate',['slug'=>$slug],'queued');
    }

    public static function status(mixed $job): string
    {
        if (!is_string($job) || !preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)) throw new \DomainException();
        return self::request('python.status',['id'=>$job],'status');
    }

    private static function request(string $operation,array $params,string $expected): string
    {
        $socket=@stream_socket_client('unix:///run/vps-control/agent.sock',$errno,$error,0.5);
        if (!$socket) throw new \RuntimeException();
        try {
            stream_set_timeout($socket,2);
            $id=implode('-',array_map(static fn($n)=>bin2hex(random_bytes($n)),[4,2,2,2,6]));
            $frame=json_encode(['version'=>1,'request_id'=>$id,'operation'=>$operation,
                'params'=>$params],JSON_THROW_ON_ERROR)."\n";
            if (fwrite($socket,$frame)!==strlen($frame)) throw new \RuntimeException();
            $reply=json_decode((string)fgets($socket,8193),true,8);
            if (($reply['version']??null)!==1 || ($reply['request_id']??null)!==$id ||
                ($reply['ok']??false)!==true || ($expected==='queued' ? ($reply['result']['status']??null)!=='queued' : !in_array($reply['result']['status']??null,['queued','active','failed','unknown'],true))) {
                throw new \RuntimeException();
            }
            return $expected==='queued' ? $id : $reply['result']['status'];
        } finally { fclose($socket); }
    }
}
