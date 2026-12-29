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

    public static function hostingParams(\PDO $db,array $post): array
    {
        $slug=$post['slug']??null;
        $action=$post['action']??null;
        if (!is_string($slug)||!is_string($action)||!in_array($action,['reserve','activate','dns-create','tls-enable'],true)) {
            throw new \DomainException('Operação de hospedagem inválida.');
        }
        SiteInventory::slug($slug);
        $q=$db->prepare("SELECT state, local_only FROM sites WHERE slug=?");
        $q->execute([$slug]);
        $site=$q->fetch(\PDO::FETCH_ASSOC);
        if (!$site || ($action==='reserve' && !in_array($site['state'],['draft','reserved'],true))
            || (in_array($action,['activate','dns-create'],true) && ($site['state']!=='reserved'||(int)$site['local_only']!==0))
            || ($action==='tls-enable' && ($site['state']!=='active'||(int)$site['local_only']!==0))) {
            throw new \DomainException('Estado do site incompatível.');
        }
        return ['slug'=>$slug,'action'=>$action];
    }

    public static function hostingProof(string $job,array $session): string
    {
        return hash_hmac('sha256','hosting:'.$job,$session['csrf_token']);
    }

    public static function hostingSubmit(array $params): string
    {
        $reply=self::request('hosting.submit',$params);
        if (($reply['status']??null)!=='queued'||!is_string($reply['request_id']??null)) throw new \RuntimeException();
        return $reply['request_id'];
    }

    public static function hostingStatus(mixed $job,mixed $proof,array $session): string
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            || !is_string($proof)||!hash_equals(self::hostingProof($job,$session),$proof)) throw new \DomainException();
        $value=self::request('hosting.status',['id'=>$job])['status']??null;
        return in_array($value,['queued','running','done','failed','review','unknown'],true)?$value:'unknown';
    }

    public static function tlsStatus(\PDO $db,array $sites): array
    {
        $active=array_filter($sites,static fn($s)=>$s['state']==='active'&&(int)$s['local_only']===0);
        $found=[];
        foreach (array_chunk(array_column($active,'slug'),40) as $slugs) {
            try {
                $values=self::request('hosting.tls-status',['slugs'=>$slugs])['sites']??[];
                if (!is_array($values)) continue;
                foreach ($active as $site) {
                    $value=$values[$site['slug']]??null;
                    if (!is_array($value)||!is_int($value['checked_at']??null)||!is_int($value['expires_at']??null)
                        ||$value['checked_at']<=0||$value['checked_at']>time()+300||$value['expires_at']<=$value['checked_at']
                        ||!is_string($value['domains_sha256']??null)) continue;
                    $names=array_column(SiteInventory::domains($db,(int)$site['id']),'domain');
                    sort($names,SORT_STRING);
                    if (!hash_equals(hash('sha256',implode("\n",$names)),$value['domains_sha256'])) continue;
                    $found[$site['slug']]=$value;
                }
            } catch (\Throwable) { continue; }
        }
        return $found;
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
            if (in_array($operation,['site.data.submit','hosting.submit'],true) && ($reply['result']['request_id']??null)!==$id) throw new \RuntimeException();
            return $reply['result'];
        } finally { fclose($socket); }
    }
}
