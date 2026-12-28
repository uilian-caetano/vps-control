<?php
declare(strict_types=1);
namespace VpsControl;

final class SiteDataJobs
{
    private const ACTIONS = [
        'files'=>['list'=>['path','offset'],'download'=>['path'],'mkdir'=>['path'],'upload'=>['path','content'],
            'replace'=>['path','content','sha256'],'move'=>['path','destination'],'remove'=>['path'],'chmod'=>['path','mode']],
        'sqlite'=>['list'=>['offset'],'create'=>['name'],'tables'=>['name','offset'],'rows'=>['name','table','offset'],
            'backup'=>['name','backup'],'restore'=>['name','backup']]
    ];
    public static function readOnly(array $p): bool
    {
        return in_array($p['action'],['list','download','tables','rows'],true);
    }

    public static function fromPost(\PDO $db,array $post): array
    {
        $kind=$post['kind']??null;
        $action=$post['action']??null;
        $slug=$post['slug']??null;
        if (!is_string($kind)||!is_string($action)||!is_string($slug)||!isset(self::ACTIONS[$kind][$action])) {
            throw new \DomainException('Operação inválida');
        }
        SiteInventory::slug($slug);
        $q=$db->prepare("SELECT 1 FROM sites WHERE slug=? AND state IN ('reserved','active')");
        $q->execute([$slug]);
        if (!$q->fetchColumn()) throw new \DomainException('Site não provisionado');
        $p=['kind'=>$kind,'action'=>$action,'slug'=>$slug];
        foreach (self::ACTIONS[$kind][$action] as $key) {
            $value=$post[$key]??'';
            if (!is_string($value)) throw new \DomainException('Campo inválido');
            if ($key==='offset') {
                if (!preg_match('/\A[0-9]{1,6}\z/D',$value) || (int)$value>100000) throw new \DomainException();
                $p[$key]=(int)$value;
            } elseif ($key==='content') {
                if (strlen($value)>2048) throw new \DomainException('Limite web 2 KiB');
                $p[$key]=base64_encode($value);
            } else {
                if (strlen($value)>1536 || str_contains($value,"\0")) throw new \DomainException();
                $p[$key]=$value;
            }
        }
        return $p;
    }

    public static function proof(string $job,array $session): string
    {
        return hash_hmac('sha256',$job,$session['csrf_token']);
    }
    public static function status(mixed $job,mixed $proof,array $session): array
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            || !is_string($proof)||!hash_equals(self::proof($job,$session),$proof)) throw new \DomainException();
        return self::request('site.data.status',['id'=>$job]);
    }

    public static function submit(array $params): string
    {
        $reply=self::request('site.data.submit',$params);
        if (($reply['status']??null)!=='queued'||!is_string($reply['request_id']??null)) throw new \RuntimeException();
        return $reply['request_id'];
    }

    private static function request(string $operation,array $params): array
    {
        $socket=@stream_socket_client('unix:///run/vps-control/agent.sock',$errno,$error,0.5);
        if (!$socket) throw new \RuntimeException();
        try {
            stream_set_timeout($socket,2);
            $id=implode('-',array_map(static fn($n)=>bin2hex(random_bytes($n)),[4,2,2,2,6]));
            $frame=json_encode(['version'=>1,'request_id'=>$id,'operation'=>$operation,'params'=>$params],JSON_THROW_ON_ERROR)."\n";
            if (strlen($frame)>8192 || fwrite($socket,$frame)!==strlen($frame)) throw new \RuntimeException();
            $reply=json_decode((string)fgets($socket,8193),true,8);
            if (($reply['version']??null)!==1 || ($reply['request_id']??null)!==$id ||
                ($reply['ok']??false)!==true || !is_array($reply['result']??null)) throw new \RuntimeException();
            if ($operation==='site.data.submit' && ($reply['result']['request_id']??null)!==$id) throw new \RuntimeException();
            return $reply['result'];
        } finally { fclose($socket); }
    }
}
