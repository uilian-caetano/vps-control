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
        $socket=@stream_socket_client('unix:///run/vps-control/agent.sock',$errno,$error,0.5);
        if (!$socket) throw new \RuntimeException();
        try {
            stream_set_timeout($socket,2);
            $id=implode('-',array_map(static fn($n)=>bin2hex(random_bytes($n)),[4,2,2,2,6]));
            $frame=json_encode(['version'=>1,'request_id'=>$id,'operation'=>'python.activate',
                'params'=>['slug'=>$slug]],JSON_THROW_ON_ERROR)."\n";
            if (fwrite($socket,$frame)!==strlen($frame)) throw new \RuntimeException();
            $reply=json_decode((string)fgets($socket,8193),true,8);
            if (($reply['version']??null)!==1 || ($reply['request_id']??null)!==$id ||
                ($reply['ok']??false)!==true || ($reply['result']['status']??null)!=='queued') {
                throw new \RuntimeException();
            }
            return $id;
        } finally { fclose($socket); }
    }
}
