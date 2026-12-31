<?php
declare(strict_types=1);
namespace VpsControl;

final class SiteDataRequestException extends \RuntimeException {}

final class SiteDataJobs
{
    private const ACTIONS = [
        'files'=>['list'=>['path','offset'],'download'=>['path'],'mkdir'=>['path'],'upload'=>['path','content'],
            'replace'=>['path','content','sha256'],'move'=>['path','destination'],'remove'=>['path'],'chmod'=>['path','mode']],
        'sqlite'=>['list'=>['offset'],'create'=>['name'],'tables'=>['name','offset'],'rows'=>['name','table','offset'],
            'backup'=>['name','backup'],'restore'=>['name','backup']],
        'logs'=>['tail'=>['name']]
    ];
    public static function readOnly(array $p): bool
    {
        return in_array($p['action'],['list','download','tables','rows','tail'],true);
    }

    public static function filePath(string $value,string $slug,bool $allowRoot=false): string
    {
        SiteInventory::slug($slug);
        if (strlen($value)>1536||str_contains($value,"\0")) throw new \DomainException('Caminho de arquivo inválido.');
        $value=str_replace('\\','/',$value);
        $prefix='/srv/vps-control/sites/'.$slug.'/public';
        if ($value===$prefix||$value===$prefix.'/') $value='';
        elseif (str_starts_with($value,$prefix.'/')) $value=substr($value,strlen($prefix)+1);
        elseif (str_starts_with($value,'./')) $value=substr($value,2);
        if ($allowRoot&&($value===''||$value==='/')) return '';
        $parts=explode('/',$value);
        if (count($parts)>12) throw new \DomainException('Caminho muito longo.');
        foreach ($parts as $part) {
            if (!preg_match('/\A[A-Za-z0-9_][-A-Za-z0-9_. ]{0,126}\z/D',$part)||str_ends_with($part,'.')||str_ends_with($part,' '))
                throw new \DomainException('Informe um caminho dentro da pasta pública do site (ex.: index.php ou pasta/arquivo.txt).');
        }
        return $value;
    }

    public static function userError(\Throwable $error,string $fallback): string
    {
        if (($error instanceof \DomainException||$error instanceof SiteDataRequestException)&&$error->getMessage()!=='') return $error->getMessage();
        return $fallback;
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
            } elseif ($key==='path'||$key==='destination') {
                $p[$key]=self::filePath($value,$slug,$action==='list'&&$key==='path');
            } elseif ($kind==='sqlite'&&in_array($key,['name','backup'],true)) {
                $read=$key==='name'&&in_array($action,['tables','rows'],true);
                $pattern=$read?'/\A[A-Za-z][A-Za-z0-9_-]{0,47}(?:\.(?:sqlite3|sqlite|db))?\z/D':'/\A[A-Za-z][A-Za-z0-9_-]{0,47}\z/D';
                if(!preg_match($pattern,$value)) throw new \DomainException($read?'Informe o nome do banco ou arquivo SQLite privado.':'Informe o nome do banco sem extensão (.sqlite3).');
                $p[$key]=$value;
            } elseif ($kind==='logs'&&$key==='name') {
                if (!in_array($value,['php-error.log','python-error.log','application.log'],true)) throw new \DomainException('Log inválido.');
                $p[$key]=$value;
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

    public static function logEnableParams(\PDO $db,array $post): array
    {
        if (($post['confirm']??null)!=='yes'||!is_string($post['slug']??null)) throw new \DomainException('Confirme a ativação.');
        $site=SiteInventory::publicationTarget($db,$post['slug']);
        if ($site['state']!=='active'||$site['runtime']!=='php') throw new \DomainException('Selecione um site PHP ativo.');
        return ['action'=>'logs-enable','slug'=>$site['slug'],'fingerprint'=>$site['fingerprint']];
    }

    public static function phpProfileParams(\PDO $db,array $post): array
    {
        if (($post['confirm']??null)!=='yes'||!is_string($post['slug']??null)
            ||!in_array($post['workers']??null,['1','2'],true)) throw new \DomainException('Confirme o novo limite PHP.');
        $site=SiteInventory::publicationTarget($db,$post['slug']);
        if ($site['state']!=='active'||$site['runtime']!=='php') throw new \DomainException('Selecione um site PHP ativo.');
        return ['action'=>'php-profile','slug'=>$site['slug'],'fingerprint'=>$site['fingerprint'],'workers'=>(int)$post['workers']];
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

    public static function cloudflareState(): string
    {
        $base='/etc/vps-control-panel/';
        $files=[$base.'cloudflare.json',$base.'cloudflare.token'];
        $count=0;
        foreach ($files as $file) {
            $info=@lstat($file);
            if ($info===false) continue;
            if (($info['mode']&0170000)!==0100000 || ($info['mode']&0777)!==0600 ||
                $info['uid']!==0 || $info['nlink']!==1) return 'review';
            ++$count;
        }
        if ($count===2) return 'configured';
        if ($count!==0) return 'review';
        $key=@lstat($base.'cloudflare-ingress.pub.pem');
        if ($key===false||($key['mode']&0170000)!==0100000||($key['mode']&0777)!==0644
            ||$key['uid']!==0||$key['nlink']!==1||$key['size']<1||$key['size']>8192) return 'unavailable';
        return 'ready';
    }

    public static function encryptCloudflareToken(string $secret,string $publicKey): string
    {
        if (!preg_match('/\A[A-Za-z0-9_-]{20,200}\z/D',$secret)) throw new \DomainException('Token invalido.');
        $key=@openssl_pkey_get_public($publicKey);
        $details=$key===false?false:openssl_pkey_get_details($key);
        if (!is_array($details)||$details['bits']!==3072||$details['type']!==OPENSSL_KEYTYPE_RSA
            ||!@openssl_public_encrypt($secret,$ciphertext,$key,OPENSSL_PKCS1_OAEP_PADDING)
            ||strlen($ciphertext)!==384) throw new \RuntimeException('Chave de ingresso indisponivel.');
        return base64_encode($ciphertext);
    }

    public static function cloudflareIngressReady(): bool
    {
        $path='/etc/vps-control-panel/cloudflare-ingress.pub.pem';$info=@lstat($path);
        return is_array($info)&&($info['mode']&0170000)===0100000&&($info['mode']&0777)===0644
            &&$info['uid']===0&&$info['nlink']===1&&is_readable($path);
    }

    public static function zoneEnvelope(string $zone,string $id,string $secret,string $publicKey): array
    {
        SiteInventory::domain($zone,false);
        if (!preg_match('/\A[a-f0-9]{32}\z/D',$id)) throw new \DomainException('ID de zona inválido.');
        return ['action'=>'dns-zone-configure','zone_name'=>$zone,'zone_id'=>$id,
                'ciphertext'=>self::encryptCloudflareToken($secret,$publicKey)];
    }

    public static function zoneParams(array $post): array
    {
        $action=$post['action']??null;
        if ($action==='dns-zone-enable') return ['action'=>'dns-zone-enable'];
        if ($action!=='dns-zone-configure'||!is_string($post['zone_name']??null)||!is_string($post['zone_id']??null)
            ||!is_string($post['api_token']??null)||!self::cloudflareIngressReady()) throw new \DomainException('Configuração indisponível.');
        $key=@file_get_contents('/etc/vps-control-panel/cloudflare-ingress.pub.pem',false,null,0,8192);
        if (!is_string($key)) throw new \RuntimeException();
        return self::zoneEnvelope(strtolower(trim($post['zone_name'])),trim($post['zone_id']),$post['api_token'],$key);
    }

    public static function cloudflareZones(): ?array
    {
        $zones=[];$offset=0;
        for ($page=0;$page<4;++$page) {
            try {$result=self::request('hosting.zones',['offset'=>$offset]);}
            catch (\Throwable) {return null;}
            if (($result['available']??null)!==true||!is_array($result['zones']??null)||count($result['zones'])>15) return null;
            foreach ($result['zones'] as $zone) {
                if (!is_array($zone)||!is_string($zone['zone_id']??null)||!preg_match('/\A[a-f0-9]{32}\z/D',$zone['zone_id'])
                    ||!is_string($zone['zone_name']??null)||!in_array($zone['mode']??null,['zone','allowlist'],true)
                    ||!is_bool($zone['legacy']??null)) return null;
                try {SiteInventory::domain($zone['zone_name'],false);} catch (\Throwable) {return null;}
                if (isset($zones[$zone['zone_id']])) return null;
                $zones[$zone['zone_id']]=array_intersect_key($zone,array_flip(['zone_id','zone_name','mode','legacy']));
            }
            $next=$result['next']??null;
            if ($next===null) return array_values($zones);
            if (!is_int($next)||$next<=$offset||$next>50) return null;
            $offset=$next;
        }
        return null;
    }

    public static function hostingParams(\PDO $db,array $post): array
    {
        $slug=$post['slug']??null;
        $action=$post['action']??null;
        if (!is_string($slug)||!is_string($action)||!in_array($action,['reserve','activate','dns-create','dns-configure','tls-enable'],true)) {
            throw new \DomainException('Operação de hospedagem inválida.');
        }
        SiteInventory::slug($slug);
        $q=$db->prepare("SELECT state, local_only FROM sites WHERE slug=?");
        $q->execute([$slug]);
        $site=$q->fetch(\PDO::FETCH_ASSOC);
        if (!$site || ($action==='reserve' && !in_array($site['state'],['draft','reserved'],true))
            || (in_array($action,['activate','dns-create','dns-configure'],true) && ($site['state']!=='reserved'||(int)$site['local_only']!==0))
            || ($action==='tls-enable' && ($site['state']!=='active'||(int)$site['local_only']!==0))) {
            throw new \DomainException('Estado do site incompatível.');
        }
        if ($action==='dns-configure') {
            $zone=$post['zone_name']??null;
            $id=$post['zone_id']??null;
            $secret=$post['api_token']??null;
            if (!is_string($zone)||!is_string($id)||!is_string($secret)
                ||!preg_match('/\A[a-f0-9]{32}\z/D',$id)
                ||self::cloudflareState()!=='ready') throw new \DomainException('Configuracao indisponivel.');
            SiteInventory::domain($zone,false);
            $publicKey=@file_get_contents('/etc/vps-control-panel/cloudflare-ingress.pub.pem',false,null,0,8192);
            if (!is_string($publicKey)) throw new \RuntimeException();
            return ['slug'=>$slug,'action'=>$action,'zone_name'=>$zone,'zone_id'=>$id,
                    'ciphertext'=>self::encryptCloudflareToken($secret,$publicKey)];
        }
        return ['slug'=>$slug,'action'=>$action];
    }

    public static function publicationEntry(mixed $value,string $fingerprint,int $now): ?array
    {
        if (!is_array($value)||!is_string($value['fingerprint']??null)||!hash_equals($fingerprint,$value['fingerprint'])
            ||!is_string($value['job']??null)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$value['job'])
            ||!in_array($value['stage']??null,['starting','reserve','runtime','runtime-capacity','dns','dns-wait','http','http-capacity','ssl','remove','complete'],true)
            ||!in_array($value['status']??null,['running','done','failed','review'],true)
            ||(($value['stage']==='complete')!==($value['status']==='done'))
            ||(in_array($value['stage'],['http-capacity','runtime-capacity'],true)&&$value['status']!=='failed')
            ||!is_int($value['updated_at']??null)||$value['updated_at']<1||$value['updated_at']>$now+300) return null;
        return array_intersect_key($value,array_flip(['fingerprint','job','stage','status','updated_at']));
    }

    public static function publicationStatus(\PDO $db,array $sites): array
    {
        $found=[];
        foreach (array_chunk(array_column($sites,'slug'),20) as $slugs) {
            try {$values=self::request('hosting.publication-status',['slugs'=>$slugs])['sites']??[];}
            catch (\Throwable) {continue;}
            if (!is_array($values)) continue;
            foreach ($slugs as $slug) {
                try {
                    $site=SiteInventory::publicationTarget($db,$slug);
                    $value=self::publicationEntry($values[$slug]??null,$site['fingerprint'],time());
                    if ($value!==null&&$value['stage']==='remove'&&$value['status']==='review') {
                        try {
                            $detail=self::request('hosting.status',['id'=>$value['job']]);
                            if (($detail['status']??null)==='review'&&($detail['stage']??null)==='remove'
                                &&in_array($detail['reason']??null,['inventory','sftp','account','checkpoint','http','renewal','dns','deactivate','quarantine','commit','unknown'],true))
                                $value['removal_reason']=$detail['reason'];
                        } catch (\Throwable) { /* the original root status is preserved */ }
                    }
                    if ($value!==null) $found[$slug]=$value;
                } catch (\Throwable) {continue;}
            }
        }
        return $found;
    }

    public static function removalParams(\PDO $db,array $post): array
    {
        $slug=$post['slug']??null;$domain=$post['domain_confirm']??null;
        if (!is_string($slug)||!is_string($domain)) throw new \DomainException('Informe o nome do domínio para confirmar.');
        $site=SiteInventory::publicationTarget($db,$slug);
        $domain=strtolower(trim($domain));
        // Accept a pasted URL only when it denotes the exact host, no path/query/port.
        if (preg_match('~\Ahttps?://([a-z0-9.-]+)/?\z~D',$domain,$match)) $domain=$match[1];
        if (!hash_equals($site['primary_domain'],$domain)) throw new \DomainException('Confirme exatamente o domínio principal exibido, sem caminho ou porta.');
        return ['slug'=>$slug,'action'=>'remove','fingerprint'=>$site['fingerprint'],'domain'=>$site['primary_domain']];
    }

    public static function removalResumeParams(\PDO $db,array $post): array
    {
        $params=self::removalParams($db,$post);$slug=$params['slug'];
        // The root transaction distinguishes a preflight refusal (without
        // any removal journal or backup) from an independently proved
        // resumable checkpoint. The panel never decides that a mutation is safe.
        $values=self::request('hosting.publication-status',['slugs'=>[$slug]])['sites']??[];
        $status=self::publicationEntry($values[$slug]??null,$params['fingerprint'],time());
        if (($status['stage']??null)!=='remove'||($status['status']??null)!=='review') throw new \DomainException('Não existe uma remoção pendente de revisão.');
        $params['action']='remove-resume';
        return $params;
    }

    public static function publicationParams(\PDO $db,string $slug,bool $initial): array
    {
        $site=SiteInventory::publicationTarget($db,$slug);$retry=false;
        if ($site['runtime']!=='php'&&!self::pythonAvailable($db)) throw new \DomainException('Publicação Python ainda indisponível.');
        if ($initial) {
            if ($site['state']!=='draft') throw new \DomainException('Novo cadastro obrigatorio.');
        } else {
            // Failure/retry flags come from the root projection, never POST.
            $values=self::request('hosting.publication-status',['slugs'=>[$slug]])['sites']??[];
            if (!is_array($values)) throw new \RuntimeException();
            $value=self::publicationEntry($values[$slug]??null,$site['fingerprint'],time());
            if (($value['stage']??null)==='remove') throw new \DomainException('Remoção exige revisão.');
            if ($value!==null&&$value['status']!=='failed'&&!($value['status']==='review'&&in_array($value['stage'],$site['runtime']==='php'?['http','ssl']:['runtime','http','ssl'],true))) throw new \DomainException('Publicacao em curso, concluida ou exige revisao.');
            $retry=$value!==null;
            if ((int)$site['local_only']===1&&$site['state']!=='draft'&&!$retry) throw new \DomainException('Conta local ja preparada.');
            if ($site['state']==='active'&&!$retry) {
                $ssl=self::tlsStatus($db,[$site])[$slug]??null;
                if ($ssl!==null&&$ssl['expires_at']>time()) throw new \DomainException('HTTPS ja verificado.');
            }
        }
        return ['slug'=>$slug,'action'=>'publish','fingerprint'=>$site['fingerprint'],'retry'=>$retry];
    }

    public static function pythonAvailable(\PDO $db): bool
    {
        if (PanelDatabase::version($db)!==6) return false;
        try {$value=self::request('hosting.python-info',[]);}
        catch (\Throwable) {return false;}
        return ($value['available']??null)===true;
    }

    public static function sftpKey(mixed $key): string
    {
        if (!is_string($key)||strlen($key)<40||strlen($key)>500||str_contains($key,"\0")||strpbrk($key,"\r\n\t")!==false) throw new \DomainException('Informe uma chave pública Ed25519 em uma única linha.');
        $parts=preg_split('/ +/',trim($key));
        if (count($parts)<2||$parts[0]!=='ssh-ed25519'||!preg_match('/\A[A-Za-z0-9+\/]+={0,2}\z/D',$parts[1])) throw new \DomainException('Somente chaves públicas Ed25519.');
        $raw=base64_decode($parts[1],true);
        if (!is_string($raw)||strlen($raw)!==51||substr($raw,0,19)!==(pack('N',11).'ssh-ed25519'.pack('N',32))) throw new \DomainException('Formato de chave pública inválido.');
        return 'ssh-ed25519 '.base64_encode($raw);
    }

    /** Canonical local-only connection: never infer a public host from HTTP/DNS. */
    public static function sftpConnection(string $slug, ?array $entry): ?array
    {
        SiteInventory::slug($slug);
        if ($entry===null||!in_array($entry['method']??null,['key','password'],true)) return null;
        $login=$entry['login']??('vps-site-'.$slug);
        if (!self::validSftpLogin($slug,$login)) return null;
        return ['host'=>'127.0.0.1','port'=>2222,'login'=>$login,'path'=>'/public',
            'url'=>'sftp://'.rawurlencode($login).'@127.0.0.1:2222','external'=>false];
    }

    private static function validSftpLogin(string $slug,mixed $login): bool
    {
        return is_string($login)&&($login==='vps-site-'.$slug||
            (preg_match('/\A[a-z](?:[a-z0-9-]{0,30}[a-z0-9])?\z/D',$login)
            &&!preg_match('/\A(?:vps-|systemd-|cdns-)/D',$login)
            &&!in_array($login,['root','admin','administrator','sshd','nobody','www-data','daemon','system','ftp','sftp','backup','operator','postmaster','mail','sudo','cdns'],true)));
    }

    public static function sftpInfo(array $sites): ?array
    {
        $slugs=array_column(array_filter($sites,static fn($site)=>in_array($site['state'],['reserved','active'],true)),'slug');
        if (!$slugs) return ['records'=>[],'password_available'=>false];
        $found=[];$passwordAvailable=null;
        try {
            foreach(array_chunk($slugs,20) as $batch) {
                foreach($batch as $slug) SiteInventory::slug($slug);
                $value=self::request('sftp.info',['slugs'=>$batch]);
                if (($value['available']??null)!==true||!is_array($value['records']??null)||count($value['records'])>count($batch)) return null;
                $available=$value['password_available']??false;
                if (!is_bool($available)||($passwordAvailable!==null&&$passwordAvailable!==$available)) return null;
                $passwordAvailable=$available;
                foreach($value['records'] as $entry) {
                    if (!is_array($entry)||!is_string($entry['slug']??null)||!in_array($entry['slug'],$batch,true)
                        ||isset($found[$entry['slug']])) return null;
                    $method=$entry['method']??'key';$fields=array_keys($entry);sort($fields);
                    $login=$entry['login']??null;
                    if (array_key_exists('login',$entry)) {
                        if (!self::validSftpLogin($entry['slug'],$login)) return null;
                        $fields=array_values(array_diff($fields,['login']));
                    }
                    $export=$entry['private_export']??null;
                    if (array_key_exists('private_export',$entry)) {
                        if ($login===null||!is_array($export)||count($export)!==3
                            ||!is_int($export['files']??null)||$export['files']<0||$export['files']>19
                            ||!is_int($export['bytes']??null)||$export['bytes']<0||$export['bytes']>67108864
                            ||!is_int($export['created_at']??null)||$export['created_at']<1||$export['created_at']>time()+60) return null;
                        $fields=array_values(array_diff($fields,['private_export']));
                    }
                    if ($method==='key') {
                        if (!in_array($fields,[['fingerprint','slug'],['fingerprint','method','slug']],true)
                            ||!is_string($entry['fingerprint']??null)||!preg_match('/\ASHA256:[A-Za-z0-9+\/]{43}\z/D',$entry['fingerprint'])) return null;
                        $found[$entry['slug']]=['method'=>'key','fingerprint'=>$entry['fingerprint']];
                    } elseif ($method==='password'&&$fields===['method','slug']) {
                        $found[$entry['slug']]=['method'=>'password'];
                    } else return null;
                    if ($login!==null) $found[$entry['slug']]['login']=$login;
                    if ($export!==null) $found[$entry['slug']]['private_export']=$export;
                }
            }
            return ['records'=>$found,'password_available'=>$passwordAvailable===true];
        } catch (\Throwable) {return null;}
    }

    public static function validateSftpPassword(mixed $password,mixed $confirmation): void
    {
        if (!is_string($password)||!is_string($confirmation)||strlen($password)>64||preg_match_all('/./us',$password)<10
            ||preg_match('/[\x00-\x1F\x7F]/',$password)||trim($password)===''||!hash_equals($password,$confirmation)) throw new \DomainException('Informe uma senha exclusiva com pelo menos 10 caracteres e no máximo 64 bytes, sem caracteres de controle, e confirme-a.');
    }

    public static function sftpPasswordEnvelope(mixed $password,mixed $confirmation,string $slug,string $fingerprint,string $publicKey): string
    {
        SiteInventory::slug($slug);
        self::validateSftpPassword($password,$confirmation);
        if (!preg_match('/\A[a-f0-9]{64}\z/D',$fingerprint)) throw new \RuntimeException();
        $key=@openssl_pkey_get_public($publicKey);$details=$key===false?false:openssl_pkey_get_details($key);
        if (!is_array($details)||($details['type']??null)!==OPENSSL_KEYTYPE_RSA||($details['bits']??null)!==3072) throw new \RuntimeException();
        $hash=password_hash($password,PASSWORD_BCRYPT,['cost'=>12]);
        if (!is_string($hash)||!preg_match('/\A\$2y\$12\$[.\/A-Za-z0-9]{53}\z/D',$hash)) throw new \RuntimeException();
        $payload=json_encode(['purpose'=>'sftp-password-v1','slug'=>$slug,'fingerprint'=>$fingerprint,'hash'=>$hash],JSON_THROW_ON_ERROR);
        if (strlen($payload)>342||!openssl_public_encrypt($payload,$cipher,$key,OPENSSL_PKCS1_OAEP_PADDING)||strlen($cipher)!==384) throw new \RuntimeException();
        unset($password,$confirmation,$hash,$payload);
        return base64_encode($cipher);
    }

    public static function sftpParams(\PDO $db,array $post): array
    {
        $action=$post['action']??null;$slug=$post['slug']??null;
        if (!in_array($action,['grant','grant-password','revoke','recover-first','private-refresh','private-clear'],true)||!is_string($slug)||($post['confirm']??null)!=='yes') throw new \DomainException('Confirmação obrigatória.');
        $site=SiteInventory::publicationTarget($db,$slug);
        if (!in_array($site['state'],['reserved','active'],true)) throw new \DomainException('A conta do site ainda não foi criada.');
        $params=['action'=>$action,'slug'=>$slug,'fingerprint'=>$site['fingerprint']];
        if ($action==='grant') $params['key']=self::sftpKey($post['public_key']??null);
        elseif ($action==='grant-password') {
            // Route checks the actual feature gate and authenticated session before
            // deriving a bcrypt hash. Queue receives only a bound envelope.
            $publicKey=@file_get_contents('/etc/vps-control-panel/sftp-password-ingress.pub.pem',false,null,0,8192);
            if (!is_string($publicKey)) throw new \DomainException('Senha SFTP ainda indisponível.');
            $params['ciphertext']=self::sftpPasswordEnvelope($post['sftp_password']??null,$post['sftp_password_confirm']??null,$slug,$site['fingerprint'],$publicKey);
        } elseif (in_array($action,['revoke','recover-first'],true)) self::removalParams($db,$post); // exact domain confirmation, no removal submitted
        return $params;
    }

    public static function sftpProof(string $job,array $session): string
    {
        return hash_hmac('sha256','sftp:'.$job,$session['csrf_token']);
    }

    public static function sftpSubmit(array $params): string
    {
        $reply=self::request('sftp.submit',$params);
        if (($reply['status']??null)!=='queued'||!is_string($reply['request_id']??null)) throw new \RuntimeException();
        return $reply['request_id'];
    }

    public static function sftpStatus(mixed $job,mixed $proof,array $session): string
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::sftpProof($job,$session),$proof)) throw new \DomainException();
        $value=self::request('sftp.status',['id'=>$job])['status']??null;
        return in_array($value,['queued','running','done','failed','review','unknown'],true)?$value:'unknown';
    }

    public static function pythonSourceParams(array $site,array $post): array
    {
        $source=$post['source']??null;
        if (($post['snapshot']??null)!=='yes'||($post['confirm']??null)!=='yes') throw new \DomainException('Confirme o snapshot de recuperação e a publicação.');
        if (($site['state']??null)!=='active'||!in_array($site['runtime']??null,['python-wsgi','python-asgi'],true)
            ||(int)($site['local_only']??1)!==0||!is_string($site['slug']??null)||!is_string($site['fingerprint']??null)
            ||!preg_match('/\A[a-f0-9]{64}\z/D',$site['fingerprint'])) throw new \DomainException('Selecione um site Python público ativo.');
        SiteInventory::slug($site['slug']);
        if (!is_string($source)||strlen($source)<1||strlen($source)>2048||str_contains($source,"\0")||preg_match('//u',$source)!==1) throw new \DomainException('Envie código UTF-8 de até 2 KiB.');
        return ['action'=>'python-deploy','slug'=>$site['slug'],'fingerprint'=>$site['fingerprint'],
            'source'=>base64_encode($source),'source_sha'=>hash('sha256',$source),'snapshot'=>true];
    }

    public static function pythonDeployParams(\PDO $db,array $post): array
    {
        if (!self::pythonAvailable($db)||!is_string($post['slug']??null)) throw new \DomainException('Python ainda não homologado.');
        $site=SiteInventory::publicationTarget($db,$post['slug']);$tls=self::tlsStatus($db,[$site]);
        if (!isset($tls[$site['slug']])||$tls[$site['slug']]['expires_at']<=time()) throw new \DomainException('HTTPS válido obrigatório.');
        return self::pythonSourceParams($site,$post);
    }

    public static function pythonDeploymentStatus(mixed $job,mixed $proof,array $session): array
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::hostingProof($job,$session),$proof)) throw new \DomainException();
        $reply=self::request('hosting.status',['id'=>$job]);$value=$reply['status']??null;
        if (!in_array($value,['queued','running','done','failed','review','unknown'],true)) $value='unknown';
        $result=$reply['python_result']??null;
        if (($value==='done'&&$result!=='deployed')||($value==='failed'&&!in_array($result,['rolled_back','window','busy'],true))) $value='review';
        return ['status'=>$value,'result'=>in_array($value,['done','failed'],true)?$result:null];
    }

    public static function firewallInfo(): array
    {
        $unknown=['status'=>'unavailable','checked_at'=>null];
        try{
            $v=self::request('firewall.info',[]);
            $keys=array_keys($v);sort($keys);
            if($keys!==['checked_at','status']||!in_array($v['status'],['unavailable','stale','review','not-configured'],true)
                ||($v['checked_at']!==null&&(!is_int($v['checked_at'])||$v['checked_at']<1||$v['checked_at']>time()+30))
                ||($v['checked_at']===null&&$v['status']!=='unavailable'))return $unknown;
            if($v['checked_at']!==null&&time()-$v['checked_at']>420)$v['status']='stale';
            return $v;
        }catch(\Throwable){return $unknown;}
    }

    public static function validSiteBackupReadiness(mixed $value): bool
    {
        if(!is_array($value))return false;
        $keys=array_keys($value);sort($keys);
        $reasons=['not-prepared'=>['not-prepared'],'prepared'=>['ready'],
            'review'=>['storage-base','active-recovery','log-recovery','legacy-layout','partial-setup','cipher-account','setup-journal','review-unknown'],
            'unavailable'=>['projection-missing','projection-invalid','projection-version','projection-stale','agent-unavailable']];
        return $keys===['reason','status']&&is_string($value['status'])&&is_string($value['reason'])
            &&isset($reasons[$value['status']])&&in_array($value['reason'],$reasons[$value['status']],true);
    }
    public static function siteBackupInfo(): array
    {
        $unknown=['status'=>'unavailable','reason'=>'agent-unavailable'];
        try {$value=self::request('hosting.backup-info',[]);
            return self::validSiteBackupReadiness($value)?$value:$unknown;
        }catch(\Throwable){return $unknown;}
    }
    public static function siteBackupReadiness(): string
    {
        return self::siteBackupInfo()['status'];
    }
    public static function siteBackupProof(string $job,array $session): string
    {
        return hash_hmac('sha256','site-backup:'.$job,$session['csrf_token']);
    }
    public static function validSiteBackupPlan(mixed $plan): bool
    {
        if(!is_array($plan))return false;
        $keys=array_keys($plan);sort($keys);
        $verify=in_array($plan['operation']??null,['verify','restore','active-restore'],true);
        return $keys===($verify?['admitted_bytes','approval','archive_id','fingerprint','operation','site']:['admitted_bytes','approval','fingerprint','operation','site'])
            &&(!$verify||(is_string($plan['archive_id'])&&preg_match('/\A[a-f0-9]{64}\z/D',$plan['archive_id'])===1))
            &&is_string($plan['site'])&&preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$plan['site'])===1
            &&is_string($plan['fingerprint'])&&preg_match('/\A[a-f0-9]{64}\z/D',$plan['fingerprint'])===1
            &&is_string($plan['approval'])&&preg_match('/\A[a-f0-9]{64}\z/D',$plan['approval'])===1
            &&is_int($plan['admitted_bytes'])
            &&((in_array($plan['operation'],['initialize','key','verify','restore','active-restore'],true)&&$plan['admitted_bytes']===0)
                ||(in_array($plan['operation'],['backup','active-backup'],true)&&in_array($plan['admitted_bytes'],[1048576,4194304,8388608,16777216,33554432],true)));
    }
    public static function siteBackupPlanParams(\PDO $db,mixed $slug,mixed $operation,mixed $mib,mixed $archive=null): array
    {
        if(!is_string($slug)||!in_array($operation,['initialize','key','backup','verify','restore','active-backup','active-restore'],true))throw new \DomainException();
        $expected=$operation==='initialize'?'not-prepared':'prepared';
        if(self::siteBackupReadiness()!==$expected)throw new \DomainException('Serviço de backup ainda não disponível para esta operação.');
        $site=SiteInventory::publicationTarget($db,$slug);
        if(in_array($operation,['initialize','key'],true)){
            if(!in_array($site['state'],['reserved','active'],true))throw new \DomainException('Conta do site ainda indisponível.');
        }elseif(in_array($operation,['active-backup','active-restore'],true)){
            if($site['state']!=='active'||($site['runtime']??null)!=='php')throw new \DomainException('Selecione site PHP ativo para operação com manutenção.');
        }elseif($site['state']!=='reserved')throw new \DomainException('Somente site reservado e inativo nesta operação.');
        $action=match($operation){'initialize'=>'backup-site-init-plan','key'=>'backup-site-key-plan','verify'=>'backup-site-verify-plan','restore'=>'backup-site-restore-plan','active-backup'=>'backup-active-plan','active-restore'=>'backup-active-restore-plan',default=>'backup-site-plan'};
        $params=['action'=>$action,'slug'=>$slug,'fingerprint'=>$site['fingerprint']];
        if(in_array($operation,['verify','restore','active-restore'],true)){
            if(!is_string($archive)||preg_match('/\A[a-f0-9]{64}\z/D',$archive)!==1)throw new \DomainException('Arquivo inválido.');
            $params['archive_id']=$archive;
        }
        if(in_array($operation,['backup','active-backup'],true)){
            if(!is_string($mib)||!in_array($mib,['1','4','8','16','32'],true))throw new \DomainException('Limite inválido.');
            $params['admitted_bytes']=(int)$mib*1048576;
        }
        return $params;
    }
    public static function siteBackupApplyParams(\PDO $db,mixed $plan,mixed $approval,mixed $snapshot,mixed $confirm): array
    {
        if(!self::validSiteBackupPlan($plan)||!is_string($approval)||!hash_equals($plan['approval'],$approval)
            ||$snapshot!=='yes'||$confirm!==match($plan['operation']){'restore'=>'replace-and-retain','active-backup'=>'pause-and-resume','active-restore'=>'pause-replace-resume',default=>'yes'})throw new \DomainException();
        $params=self::siteBackupPlanParams($db,$plan['site'],$plan['operation'],(string)intdiv($plan['admitted_bytes'],1048576),$plan['archive_id']??null);
        if(!hash_equals($params['fingerprint'],$plan['fingerprint'])||($params['admitted_bytes']??0)!==$plan['admitted_bytes'])
            throw new \DomainException('Site ou limite alterado; revise o plano.');
        $params['action']=str_replace('-plan','-apply',$params['action']);
        return $params+['approval'=>$approval,'snapshot'=>true]+(in_array($plan['operation'],['active-backup','active-restore'],true)?['downtime'=>true]:[]);
    }
    public static function siteBackupListParams(\PDO $db,mixed $slug,mixed $offset): array
    {
        if(!is_string($slug)||!is_string($offset)||preg_match('/\A(?:0|[1-6][0-9])\z/D',$offset)!==1||(int)$offset>60
            ||self::siteBackupReadiness()!=='prepared')throw new \DomainException('Inventário indisponível.');
        $site=SiteInventory::publicationTarget($db,$slug);
        if(!in_array($site['state'],['reserved','active'],true))throw new \DomainException('Conta ainda indisponível.');
        return ['action'=>'backup-site-list','slug'=>$slug,'fingerprint'=>$site['fingerprint'],'offset'=>(int)$offset];
    }
    private static function validSiteBackupInventory(mixed $value): bool
    {
        if(!is_array($value))return false;$keys=array_keys($value);sort($keys);
        // A previously completed job may still use the old exact receipt.
        if(!in_array($keys,[['archives','next','offset','site','verified_content'],['archives','history_remaining','next','offset','site','verified_content']],true)
            ||(array_key_exists('history_remaining',$value)&&(!is_int($value['history_remaining'])||$value['history_remaining']<0||$value['history_remaining']>64))
            ||$value['verified_content']!==false
            ||!is_string($value['site'])||preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$value['site'])!==1
            ||!is_int($value['offset'])||$value['offset']<0||$value['offset']>60
            ||($value['next']!==null&&(!is_int($value['next'])||$value['next']!==$value['offset']+10||$value['next']>60))
            ||!is_array($value['archives'])||count($value['archives'])>10)return false;
        foreach($value['archives'] as $row){
            if(!is_array($row))return false;$keys=array_keys($row);sort($keys);
            if($keys!==['archive_id','bytes','encrypted_bytes','files','recorded_at']||!is_string($row['archive_id'])
                ||preg_match('/\A[a-f0-9]{64}\z/D',$row['archive_id'])!==1
                ||!is_int($row['bytes'])||$row['bytes']<0||$row['bytes']>33554432
                ||!is_int($row['encrypted_bytes'])||$row['encrypted_bytes']<=0||$row['encrypted_bytes']>276824064
                ||!is_int($row['files'])||$row['files']<0||$row['files']>4096||!is_int($row['recorded_at'])||$row['recorded_at']<=0)return false;
        }
        return true;
    }
    public static function siteBackupStatus(mixed $job,mixed $proof,array $session): array
    {
        if(!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::siteBackupProof($job,$session),$proof))throw new \DomainException();
        $reply=self::request('hosting.status',['id'=>$job]);$status=$reply['status']??null;$result=$reply['site_backup_result']??null;
        if($status==='done'){
            $list=$reply['site_backup_inventory']??null;
            if(self::validSiteBackupInventory($list))return ['status'=>'done','inventory'=>$list];
            $verification=$reply['site_backup_verify_plan']??null;
            if(is_array($verification)){
                $verification+=['admitted_bytes'=>0,'operation'=>'verify'];
                if(self::validSiteBackupPlan($verification))return ['status'=>'done','plan'=>$verification];
            }
            $restoration=$reply['site_backup_restore_plan']??null;
            if(is_array($restoration)){
                $restoration+=['admitted_bytes'=>0,'operation'=>'restore'];
                if(self::validSiteBackupPlan($restoration)&&$restoration['operation']==='restore')return ['status'=>'done','plan'=>$restoration];
            }
            $activeRestore=$reply['site_backup_active_restore_plan']??null;
            if(is_array($activeRestore)){
                $activeRestore+=['admitted_bytes'=>0,'operation'=>'active-restore'];
                if(self::validSiteBackupPlan($activeRestore)&&$activeRestore['operation']==='active-restore')return ['status'=>'done','plan'=>$activeRestore];
            }
            $activePlan=$reply['site_backup_active_plan']??null;
            if(is_array($activePlan)){
                $activePlan+=['operation'=>'active-backup'];
                if(self::validSiteBackupPlan($activePlan)&&$activePlan['operation']==='active-backup')return ['status'=>'done','plan'=>$activePlan];
            }
            $plan=$reply['site_backup_setup_plan']??null;
            if(is_array($plan))$plan+=['admitted_bytes'=>0];
            else {$plan=$reply['site_backup_plan']??null;if(is_array($plan))$plan+=['operation'=>'backup'];}
            if(self::validSiteBackupPlan($plan))return ['status'=>'done','plan'=>$plan];
            if(in_array($result,['restored','restore-rolled-back'],true)
                &&($reply['originals_preserved']??null)===true&&is_string($reply['site_backup_site']??null)
                &&preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$reply['site_backup_site'])===1
                &&is_string($reply['archive_id']??null)&&preg_match('/\A[a-f0-9]{64}\z/D',$reply['archive_id'])===1)
                return ['status'=>'done','result'=>$result,'site'=>$reply['site_backup_site'],'archive'=>$reply['archive_id']];
            if(in_array($result,['initialized','key-created','created','verified'],true)&&is_string($reply['site_backup_site']??null)
                &&preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$reply['site_backup_site'])===1){
                if($result==='verified'&&($reply['live_unchanged']??null)===true&&is_string($reply['archive_id']??null)
                    &&preg_match('/\A[a-f0-9]{64}\z/D',$reply['archive_id'])===1)
                    return ['status'=>'done','result'=>$result,'site'=>$reply['site_backup_site'],'archive'=>$reply['archive_id']];
                if(in_array($result,['initialized','key-created'],true))return ['status'=>'done','result'=>$result,'site'=>$reply['site_backup_site']];
                if(is_string($reply['archive_id']??null)&&preg_match('/\A[a-f0-9]{64}\z/D',$reply['archive_id'])===1
                    &&is_int($reply['files']??null)&&$reply['files']>=0&&$reply['files']<=4096
                    &&is_int($reply['bytes']??null)&&$reply['bytes']>=0&&$reply['bytes']<=33554432)
                    return ['status'=>'done','result'=>$result,'site'=>$reply['site_backup_site'],'archive'=>$reply['archive_id'],
                            'files'=>$reply['files'],'bytes'=>$reply['bytes']];
            }
        }
        return ['status'=>in_array($status,['queued','running','review','failed'],true)?$status:'unknown'];
    }

    public static function backupProof(string $job,array $session): string
    {
        return hash_hmac('sha256','backup-status:'.$job,$session['csrf_token']);
    }

    public static function validBackupStatus(mixed $value): bool
    {
        if(!is_array($value))return false;$keys=array_keys($value);sort($keys);
        if($keys!==['count','last_service_at','latest_at','latest_bytes','status','timer_ready']
            ||!in_array($value['status'],['unknown','not-installed','running','review','recent','stale','service-query','timer-query','archive-inventory','archive-directory','archive-intermediate','archive-unknown-entry','archive-unknown-entry-recent','archive-unknown-entry-stale','archive-metadata','archive-time','archive-retention'],true)
            ||!is_bool($value['timer_ready'])||!is_int($value['count'])||$value['count']<0||$value['count']>7)return false;
        foreach(['latest_at','latest_bytes','last_service_at'] as $name)if($value[$name]!==null&&(!is_int($value[$name])||$value[$name]<=0))return false;
        if(in_array($value['status'],['archive-unknown-entry-recent','archive-unknown-entry-stale'],true)&&($value['count']<1||$value['last_service_at']===null))return false;
        return ($value['latest_at']===null)===($value['latest_bytes']===null)
            &&($value['count']===0?($value['latest_at']===null):($value['latest_at']!==null));
    }

    public static function backupStatus(mixed $job,mixed $proof,array $session): array
    {
        if(!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::backupProof($job,$session),$proof))throw new \DomainException();
        $reply=self::request('hosting.status',['id'=>$job]);$status=$reply['status']??null;
        if($status==='done'&&self::validBackupStatus($reply['backup_status']??null))return ['status'=>'done','backup'=>$reply['backup_status']];
        return ['status'=>in_array($status,['queued','running','review'],true)?$status:'unknown'];
    }

    public static function mariaProof(string $job,array $session): string
    {
        return hash_hmac('sha256','mariadb:'.$job,$session['csrf_token']);
    }

    public static function validMariaPlan(mixed $plan): bool
    {
        if(!is_array($plan)||!is_string($plan['approval']??null)||!preg_match('/\A[a-f0-9]{64}\z/D',$plan['approval']))return false;
        $keys=array_keys($plan);sort($keys);
        if(($plan['scope']??null)==='host'){
            return $keys===['approval','component','memory_mib','scope','socket']&&$plan['component']==='mariadb'
                &&$plan['memory_mib']===350&&$plan['socket']==='/run/vps-control-mariadb/mariadb.sock';
        }
        if($keys!==['approval','authentication','database','fingerprint','scope','site','user']||$plan['scope']!=='tenant'
            ||!is_string($plan['site'])||!preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$plan['site'])
            ||!is_string($plan['fingerprint'])||!preg_match('/\A[a-f0-9]{64}\z/D',$plan['fingerprint']))return false;
        return $plan['database']==='vps-'.$plan['site']&&$plan['user']==='vps-site-'.$plan['site']&&$plan['authentication']==='unix_socket';
    }

    public static function mariaTenantPlanParams(\PDO $db,mixed $slug): array
    {
        if(!is_string($slug))throw new \DomainException();
        $site=SiteInventory::publicationTarget($db,$slug);
        if($site['state']!=='active'||(int)$site['local_only']!==0)throw new \DomainException('Site público ativo obrigatório.');
        return ['action'=>'mariadb-tenant-plan','slug'=>$slug,'fingerprint'=>$site['fingerprint']];
    }

    public static function mariaApplyParams(?\PDO $db,string $scope,mixed $plan,mixed $approval,mixed $snapshot,mixed $confirm): array
    {
        if(!self::validMariaPlan($plan)||$plan['scope']!==$scope||!is_string($approval)||!hash_equals($plan['approval'],$approval)
            ||$snapshot!=='yes'||$confirm!=='yes')throw new \DomainException();
        if($scope==='host')return ['action'=>'mariadb-host-apply','approval'=>$approval,'snapshot'=>true];
        if($scope!=='tenant'||$db===null)throw new \DomainException();
        $params=self::mariaTenantPlanParams($db,$plan['site']);
        if(!hash_equals($params['fingerprint'],$plan['fingerprint']))throw new \DomainException('Site alterado; verifique o plano novamente.');
        return array_replace($params,['action'=>'mariadb-tenant-apply','approval'=>$approval,'snapshot'=>true]);
    }

    public static function mariaStatus(mixed $job,mixed $proof,array $session): array
    {
        if(!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::mariaProof($job,$session),$proof))throw new \DomainException();
        $reply=self::request('hosting.status',['id'=>$job]);$status=$reply['status']??null;$result=$reply['mariadb_result']??null;
        if($status==='done'&&self::validMariaPlan($reply['mariadb_plan']??null))return ['status'=>'done','plan'=>$reply['mariadb_plan']];
        if($status==='done'&&in_array($result,['host-active','not-active'],true))return ['status'=>'done','result'=>$result];
        if($status==='done'&&$result==='tenant-created'&&is_string($reply['mariadb_site']??null)
            &&preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$reply['mariadb_site']))return ['status'=>'done','result'=>$result,'site'=>$reply['mariadb_site']];
        if($status==='failed'&&in_array($result,['capacity','not-ready','review','exists','busy','blocked','window','stale','unavailable'],true))return ['status'=>'failed','result'=>$result];
        return ['status'=>in_array($status,['queued','running','review'],true)?$status:'unknown'];
    }

    public static function redisProof(string $job,array $session): string
    {
        return hash_hmac('sha256','redis:'.$job,$session['csrf_token']);
    }

    public static function validRedisPlan(mixed $plan): bool
    {
        if(!is_array($plan))return false;$keys=array_keys($plan);sort($keys);
        return $keys===['action','approval','fingerprint','memory_mib','site','volatile']
            &&in_array($plan['action'],['activate','deactivate'],true)&&is_string($plan['site'])
            &&preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$plan['site'])===1
            &&is_string($plan['fingerprint'])&&preg_match('/\A[a-f0-9]{64}\z/D',$plan['fingerprint'])===1
            &&$plan['memory_mib']===64&&$plan['volatile']===true
            &&is_string($plan['approval'])&&preg_match('/\A[a-f0-9]{64}\z/D',$plan['approval'])===1;
    }

    public static function redisPlanParams(\PDO $db,mixed $slug,mixed $action): array
    {
        if(!is_string($slug)||!in_array($action,['activate','deactivate'],true))throw new \DomainException();
        $site=SiteInventory::publicationTarget($db,$slug);
        if($site['state']!=='active'||(int)$site['local_only']!==0)throw new \DomainException('Site público ativo obrigatório.');
        return ['action'=>'redis-plan','slug'=>$slug,'fingerprint'=>$site['fingerprint'],'operation'=>$action];
    }

    public static function redisApplyParams(\PDO $db,mixed $plan,mixed $approval,mixed $snapshot,mixed $confirm): array
    {
        if(!self::validRedisPlan($plan)||!is_string($approval)||!hash_equals($plan['approval'],$approval)
            ||$snapshot!=='yes'||$confirm!=='yes')throw new \DomainException();
        $params=self::redisPlanParams($db,$plan['site'],$plan['action']);
        if(!hash_equals($params['fingerprint'],$plan['fingerprint']))throw new \DomainException('Site alterado; verifique o plano novamente.');
        return array_replace($params,['action'=>'redis-apply','approval'=>$approval,'snapshot'=>true]);
    }

    public static function redisStatus(mixed $job,mixed $proof,array $session): array
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::redisProof($job,$session),$proof)) throw new \DomainException();
        $reply=self::request('hosting.status',['id'=>$job]);$status=$reply['status']??null;$result=$reply['redis_result']??null;
        if($status==='done'&&self::validRedisPlan($reply['redis_plan']??null))return ['status'=>'done','plan'=>$reply['redis_plan']];
        if($status==='done'&&in_array($result,['activated','deactivated'],true)&&is_string($reply['redis_site']??null)
            &&preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D',$reply['redis_site'])===1)return ['status'=>'done','result'=>$result,'site'=>$reply['redis_site']];
        if ($status==='done'&&in_array($result,['ready','not-ready'],true)) return ['status'=>'done','result'=>$result];
        if ($status==='failed'&&in_array($result,['window','busy','blocked','capacity','stale','not-ready','unavailable'],true)) return ['status'=>'failed','result'=>$result];
        return ['status'=>in_array($status,['queued','running','review'],true)?$status:'unknown'];
    }

    public static function timezoneProof(string $job,array $session): string
    {
        return hash_hmac('sha256','timezone:'.$job,$session['csrf_token']);
    }

    public static function validTimezonePlan(mixed $value): bool
    {
        if (!is_array($value)) return false;
        $keys=array_keys($value); sort($keys);
        return $keys===['approval','current','desired','ready']
            &&$value['desired']==='America/Sao_Paulo'&&is_bool($value['ready'])
            &&is_string($value['current'])&&strlen($value['current'])<=128
            &&preg_match('~\A[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*\z~D',$value['current'])===1
            &&!array_intersect(explode('/',$value['current']),['.','..'])
            &&(!$value['ready']||$value['current']==='America/Sao_Paulo')
            &&is_string($value['approval'])&&preg_match('/\A[a-f0-9]{64}\z/D',$value['approval'])===1;
    }

    public static function timezoneStatus(mixed $job,mixed $proof,array $session): array
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::timezoneProof($job,$session),$proof)) throw new \DomainException();
        $reply=self::request('hosting.status',['id'=>$job]);$status=$reply['status']??null;$result=$reply['timezone_result']??null;
        if ($status==='done'&&self::validTimezonePlan($reply['timezone_plan']??null)) return ['status'=>'done','plan'=>$reply['timezone_plan']];
        if ($status==='done'&&$result==='applied') return ['status'=>'done','result'=>'applied'];
        if ($status==='failed'&&in_array($result,['unavailable','stale','window','busy','blocked'],true)) return ['status'=>'failed','result'=>$result];
        return ['status'=>in_array($status,['queued','running','review'],true)?$status:'unknown'];
    }

    public static function timezoneApplyParams(mixed $plan,mixed $approval,mixed $snapshot,mixed $confirm): array
    {
        if (!self::validTimezonePlan($plan)||$plan['ready']||!is_string($approval)
            ||!hash_equals($plan['approval'],$approval)||$snapshot!=='yes'||$confirm!=='yes') throw new \DomainException();
        return ['action'=>'timezone-apply','approval'=>$approval,'snapshot'=>true];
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

    public static function schemaProof(string $job,array $session): string
    {
        return hash_hmac('sha256','runtime-schema:'.$job,$session['csrf_token']);
    }

    public static function schemaStatus(mixed $job,mixed $proof,array $session): array
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::schemaProof($job,$session),$proof)) throw new \DomainException();
        $value=self::request('hosting.status',['id'=>$job]);
        $status=$value['status']??null;
        if (!in_array($status,['queued','running','done','failed','review','unknown'],true)) return ['status'=>'unknown'];
        if ($status!=='done') return ['status'=>$status];
        $plan=$value['schema_plan']??null;
        if (is_array($plan)) {
            $keys=array_keys($plan);sort($keys);
            if ($keys!==['active_build','approval','digest','domains','from','rollback_build','sites','to']
                ||$plan['from']!==5||$plan['to']!==6||!is_int($plan['sites'])||$plan['sites']<0||$plan['sites']>100
                ||!is_int($plan['domains'])||$plan['domains']<0||$plan['domains']>1000
                ||!is_int($plan['active_build'])||!is_int($plan['rollback_build'])||$plan['active_build']>999999
                ||$plan['active_build']<=$plan['rollback_build']||$plan['rollback_build']<192
                ||!is_string($plan['digest'])||!preg_match('/\A[a-f0-9]{64}\z/D',$plan['digest'])
                ||!is_string($plan['approval'])||!preg_match('/\A[a-f0-9]{64}\z/D',$plan['approval'])) return ['status'=>'review'];
            return ['status'=>'done','plan'=>$plan];
        }
        $migrated=$value['schema_migrated']??null;
        if (is_array($migrated)&&($migrated['status']??null)==='done'&&($migrated['from']??null)===5&&($migrated['to']??null)===6
            &&is_int($migrated['sites']??null)&&$migrated['sites']>=0&&$migrated['sites']<=100) return ['status'=>'done','migrated'=>true];
        return ['status'=>'unknown'];
    }

    public static function schemaApplyParams(array $plan,mixed $approval): array
    {
        if (!is_string($approval)||!preg_match('/\A[a-f0-9]{64}\z/D',$approval)
            ||!is_string($plan['approval']??null)||!hash_equals($plan['approval'],$approval)) throw new \DomainException('Verifique novamente o plano antes de confirmar.');
        return ['action'=>'schema-apply','approval'=>$approval];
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

    public static function qaInfo(): array
    {
        try {$value=self::request('qa.info',[]);$auto=$value['auto']??'unavailable';
            $result=['enabled'=>($value['enabled']??false)===true,'configured'=>($value['configured']??false)===true,
                'auto'=>in_array($auto,['disabled','waiting','checking','installing','blocked','unavailable'],true)?$auto:'unavailable'];
            $mode=$value['auto_mode']??null;$slot=$value['auto_time']??null;
            if (($mode==='interval'&&$slot===null)||($mode==='daily'&&is_string($slot)&&preg_match('/\A(?:[01][0-9]|2[0-3]):[0-5][0-9]\z/D',$slot))) {$result['auto_mode']=$mode;$result['auto_time']=$slot;}
            if (is_int($value['auto_next_check']??null)&&$value['auto_next_check']>=0) $result['auto_next_check']=$value['auto_next_check'];
            if (is_string($value['auto_build']??null)&&preg_match('/\A[0-9]{6}\z/D',$value['auto_build'])) $result['auto_build']=$value['auto_build'];
            if (in_array($value['auto_result']??null,['done','blocked','current','check_failed','disk','busy','outside_window'],true)&&is_int($value['auto_checked_at']??null)&&$value['auto_checked_at']>=0) {$result['auto_result']=$value['auto_result'];$result['auto_checked_at']=$value['auto_checked_at'];}
            return $result;}
        catch (\Throwable) {return ['enabled'=>false,'configured'=>false,'auto'=>'unavailable'];}
    }

    public static function qaEnvelope(string $secret,string $publicKey): array
    {
        if (!preg_match('/\Agithub_pat_[A-Za-z0-9_]{30,240}\z/D',$secret)) throw new \DomainException('Token fine-grained inválido.');
        $key=@openssl_pkey_get_public($publicKey);$details=$key===false?false:openssl_pkey_get_details($key);
        if (!is_array($details)||$details['bits']!==3072||$details['type']!==OPENSSL_KEYTYPE_RSA
            ||!@openssl_public_encrypt($secret,$ciphertext,$key,OPENSSL_PKCS1_OAEP_PADDING)||strlen($ciphertext)!==384) throw new \RuntimeException();
        return ['action'=>'configure','ciphertext'=>base64_encode($ciphertext)];
    }

    public static function qaDeployParams(array $post): array
    {
        $sha=$post['sha']??null;$confirm=$post['sha_confirm']??null;
        if (($post['confirm']??null)!=='yes'||!is_string($sha)||!preg_match('/\A[a-f0-9]{40}\z/D',$sha)||!is_string($confirm)||!hash_equals($sha,$confirm)) throw new \DomainException('Confirme a revisão exata.');
        return ['action'=>'deploy','sha'=>$sha];
    }

    public static function qaConfigureParams(array $post): array
    {
        $secret=$post['github_token']??null;$path='/etc/vps-control-panel/github-qa-ingress.pub.pem';$info=@lstat($path);
        if (($post['confirm']??null)!=='yes'||!is_string($secret)||!is_array($info)||($info['mode']&0170777)!==0100644||$info['uid']!==0||$info['nlink']!==1) throw new \DomainException();
        $publicKey=@file_get_contents($path,false,null,0,8192);
        if (!is_string($publicKey)) throw new \RuntimeException();
        return self::qaEnvelope($secret,$publicKey);
    }

    public static function qaScheduleParams(array $post): array
    {
        $mode=$post['mode']??null;$slot=$post['time']??null;
        if (($post['confirm']??null)!=='yes'||!in_array($mode,['interval','daily'],true)) throw new \DomainException();
        if ($mode==='interval') $slot=null;
        if ($mode==='daily'&&(!is_string($slot)||!preg_match('/\A(?:[01][0-9]|2[0-3]):[0-5][0-9]\z/D',$slot))) throw new \DomainException('Informe um horário válido.');
        return ['action'=>'auto-schedule','mode'=>$mode,'time'=>$slot];
    }

    public static function qaSubmit(array $params): string
    {
        $reply=self::request('qa.submit',$params);
        if (($reply['status']??null)!=='queued'||!is_string($reply['request_id']??null)) throw new \RuntimeException();
        return $reply['request_id'];
    }

    public static function qaProof(string $job,array $session): string
    {
        return hash_hmac('sha256','qa:'.$job,$session['csrf_token']);
    }

    public static function qaStatus(mixed $job,mixed $proof,array $session): array
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)||!is_string($proof)||!hash_equals(self::qaProof($job,$session),$proof)) throw new \DomainException();
        $value=self::request('qa.status',['id'=>$job]);$status=$value['status']??null;
        $result=['status'=>in_array($status,['queued','running','done','failed','review','unknown'],true)?$status:'unknown'];
        if ($status==='done'&&is_string($value['build']??null)&&preg_match('/\A[0-9]{6}\z/D',$value['build'])) $result['build']=$value['build'];
        if ($status==='done'&&($value['latest']??null)===false) $result['latest']=false;
        if ($status==='done'&&($value['latest']??null)===true&&isset($result['build'])&&is_string($value['sha']??null)&&preg_match('/\A[a-f0-9]{40}\z/D',$value['sha'])) { $result['latest']=true;$result['sha']=$value['sha']; }
        return $result;
    }

    private static function request(string $operation,array $params): array
    {
        $socket=@stream_socket_client('unix:///run/vps-control/agent.sock',$errno,$error,0.5);
        if (!$socket) throw new \RuntimeException();
        try {
            stream_set_timeout($socket,2);
            $id=implode('-',array_map(static fn($n)=>bin2hex(random_bytes($n)),[4,2,2,2,6]));
            $frame=json_encode(['version'=>1,'request_id'=>$id,'operation'=>$operation,'params'=>$params===[]?(object)[]:$params],JSON_THROW_ON_ERROR)."\n";
            if (strlen($frame)>8192 || fwrite($socket,$frame)!==strlen($frame)) throw new \RuntimeException();
            $reply=json_decode((string)fgets($socket,8193),true,8);
            if (($reply['version']??null)!==1 || ($reply['request_id']??null)!==$id) throw new \RuntimeException();
            if (($reply['ok']??false)!==true) {
                $reason=$reply['error']['code']??null;
                $message=match($reason){'invalid_request'=>'Dados da operação inválidos. Confira os campos informados.',
                    'queue_busy'=>'Outra operação está na fila ou a atualização está em andamento. Aguarde e tente novamente.',
                    'worker_unavailable'=>'Serviço temporariamente indisponível. Aguarde e tente novamente.',
                    default=>'Operação recusada pelo serviço.'};
                throw new SiteDataRequestException($message);
            }
            if (!is_array($reply['result']??null)) throw new \RuntimeException();
            if (in_array($operation,['site.data.submit','hosting.submit','qa.submit','sftp.submit'],true) && ($reply['result']['request_id']??null)!==$id) throw new \RuntimeException();
            return $reply['result'];
        } finally { fclose($socket); }
    }
}
