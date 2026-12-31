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

    public static function maintenanceAllowed(mixed $component): bool
    {
        return in_array($component,['python','sftp-password'],true);
    }

    public static function maintenancePlan(mixed $component): string
    {
        if (!self::maintenanceAllowed($component)) throw new \DomainException();
        return self::request('components.maintenance',['action'=>'plan','component'=>$component]);
    }

    public static function proof(string $job,array $session): string
    {
        return hash_hmac('sha256','dependency-maintenance:'.$job,$session['csrf_token']);
    }

    public static function validPlan(mixed $plan): bool
    {
        if (!is_array($plan)) return false;
        $keys=array_keys($plan);sort($keys);
        if ($keys!==['active_build','approval','component','installations','rollback_build','upgrades']
            ||!self::maintenanceAllowed($plan['component'])
            ||!is_int($plan['active_build'])||!is_int($plan['rollback_build'])
            ||$plan['rollback_build']<196||$plan['active_build']<=$plan['rollback_build']||$plan['active_build']>999999
            ||!is_string($plan['approval'])||!preg_match('/\A[a-f0-9]{64}\z/D',$plan['approval'])) return false;
        $names=[];
        foreach (['upgrades'=>['from','name','to'],'installations'=>['name','to']] as $field=>$wanted) {
            $rows=$plan[$field];
            if (!is_array($rows)||!array_is_list($rows)||count($rows)>80) return false;
            foreach ($rows as $row) {
                if (!is_array($row)) return false;
                $keys=array_keys($row);sort($keys);
                if ($keys!==$wanted||!is_string($row['name'])||strlen($row['name'])>100
                    ||!preg_match('/\A[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?\z/D',$row['name'])
                    ||isset($names[$row['name']])) return false;
                $names[$row['name']]=true;
                foreach (array_diff($wanted,['name']) as $key) {
                    if (!is_string($row[$key])||strlen($row[$key])>100
                        ||!preg_match('/\A[0-9][A-Za-z0-9.+:~\-]*\z/D',$row[$key])) return false;
                }
            }
        }
        return count($names)>0&&count($names)<=80;
    }

    public static function maintenanceStatus(mixed $job,mixed $proof,array $session): array
    {
        if (!is_string($job)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$job)
            ||!is_string($proof)||!hash_equals(self::proof($job,$session),$proof)) throw new \DomainException();
        $value=self::request('components.status',['id'=>$job],true);
        if ($value['status']==='plan'&&!self::validPlan($value['plan']??null)) return ['status'=>'review'];
        if ($value['status']==='review-plan'&&!self::validReview($value['review']??null)) return ['status'=>'review'];
        return $value;
    }

    public static function reviewPlan(): string
    {
        return self::request('components.maintenance',['action'=>'review-plan','component'=>'review']);
    }

    public static function validReview(mixed $value): bool
    {
        if (!is_array($value)) return false;
        $keys=array_keys($value);sort($keys);
        if ($keys!==['approval','blocked','cause','safe']||!is_bool($value['blocked'])||!is_bool($value['safe'])
            ||!in_array($value['cause'],['no-block','before-mutation','job-history','apt-review','sftp-review','python-review',
                'sftp-bootstrap','sftp-active','package-state','policy','services','unknown'],true)) return false;
        if ($value['safe']) return $value['blocked']&&$value['cause']==='before-mutation'&&is_string($value['approval'])
            &&preg_match('/\A[a-f0-9]{64}\z/D',$value['approval'])===1;
        return $value['approval']===null;
    }

    public static function reviewApply(array $plan,mixed $approval,mixed $snapshot): string
    {
        if (!self::validReview($plan)||!$plan['safe']||!is_string($approval)||!hash_equals($plan['approval'],$approval)||$snapshot!=='yes')
            throw new \DomainException('Revisão não autoriza liberação');
        return self::request('components.maintenance',['action'=>'review-apply','component'=>'review','approval'=>$approval,'snapshot'=>true]);
    }

    public static function maintenanceApply(array $plan,mixed $approval,mixed $snapshot): string
    {
        if (!self::validPlan($plan)||!is_string($approval)||!hash_equals($plan['approval'],$approval)||$snapshot!=='yes')
            throw new \DomainException('Plano e snapshot obrigatórios');
        return self::request('components.maintenance',['action'=>'apply','component'=>$plan['component'],
            'approval'=>$approval,'snapshot'=>true]);
    }

    public static function sftpSmoke(mixed $snapshot,mixed $confirm): string
    {
        if ($snapshot!=='yes'||$confirm!=='yes') throw new \DomainException('Confirmação e snapshot obrigatórios');
        return self::request('components.maintenance',['action'=>'sftp-smoke','component'=>'sftp-password','snapshot'=>true]);
    }

    public static function pythonSmoke(mixed $snapshot,mixed $confirm): string
    {
        if ($snapshot!=='yes'||$confirm!=='yes') throw new \DomainException('Confirmação e snapshot obrigatórios');
        return self::request('components.maintenance',['action'=>'python-smoke','component'=>'python','snapshot'=>true]);
    }

    public static function overview(): array
    {
        try {$value=self::request('components.dependencies',[],true);}
        catch (\Throwable) {return ['available'=>false];}
        if (($value['available']??null)!==true||!is_bool($value['blocked']??null)
            ||!array_key_exists('pending_age',$value)||($value['pending_age']!==null&&(!is_int($value['pending_age'])||$value['pending_age']<0||$value['pending_age']>86400))
            ||!is_array($value['last']??null)||!is_bool($value['sftp_ready']??null)||!is_bool($value['python_ready']??null))
            return ['available'=>false];
        $last=[];
        foreach (['python','sftp-password'] as $component) {
            $row=$value['last'][$component]??null;
            if (!is_array($row)||($row['component']??null)!==$component
                ||!is_string($row['job']??null)||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$row['job'])
                ||!in_array($row['action']??null,['plan','apply','sftp-smoke','python-smoke'],true)
                ||!in_array($row['status']??null,['running','plan','prepared','sftp-ready','python-ready','refused','review'],true)
                ||!is_int($row['checked_at']??null)||$row['checked_at']<=0||$row['checked_at']>time()+300) continue;
            $reason=$row['reason']??null;
            if ($reason!==null&&!in_array($reason,['request','queue','window','capacity','packages','plan','stale-plan','prior-review','release','ssh','services','pam','schema','sftp-preflight','python-preflight','apply','sftp-smoke','python-smoke','retention','unknown','apt-command','apt-origin','apt-runtime','apt-scope','apt-format','apt-recheck'],true)) continue;
            $last[$component]=['component'=>$component,'action'=>$row['action'],'job'=>$row['job'],'status'=>$row['status'],
                'reason'=>$reason,'checked_at'=>$row['checked_at']];
        }
        $review=$value['review_last']??null;
        if (!is_array($review)||!isset($review['job'],$review['status'],$review['checked_at'])||!array_key_exists('reason',$review)
            ||!is_string($review['job'])||!preg_match('/\A[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\z/D',$review['job'])
            ||!in_array($review['status'],['review-cleared','review-refused'],true)
            ||!is_int($review['checked_at'])||$review['checked_at']<=0||$review['checked_at']>time()+300
            ||($review['status']==='review-cleared'&&$review['reason']!==null)
            ||($review['status']==='review-refused'&&!self::validReviewFailure($review['reason']))) $review=null;
        else $review=['job'=>$review['job'],'status'=>$review['status'],'reason'=>$review['reason'],'checked_at'=>$review['checked_at']];
        return ['available'=>true,'blocked'=>$value['blocked'],'pending_age'=>$value['pending_age'],'last'=>$last,'review_last'=>$review,
            'sftp_ready'=>$value['sftp_ready'],'python_ready'=>$value['python_ready']];
    }

    public static function preparationControls(array $overview,array $states): array
    {
        $enabled=($overview['available']??false)===true&&($overview['blocked']??true)===false
            &&array_key_exists('pending_age',$overview)&&$overview['pending_age']===null;
        return ['prepare'=>$enabled,
            'sftp_smoke'=>$enabled&&($states['sftp-password']??null)==='Pacote instalado',
            'python_smoke'=>$enabled&&($states['python']??null)==='Pacote instalado'];
    }

    /** Display-only next step. Every POST is independently authorized by the agent. */
    public static function nextPreparationStep(string $component,array $overview,array $states): string
    {
        if (!self::maintenanceAllowed($component)||($overview['available']??false)!==true)
            return 'unavailable';
        if (($overview['blocked']??true)!==false) return 'review';
        if (!array_key_exists('pending_age',$overview)||$overview['pending_age']!==null) return 'busy';
        $ready=$component==='python'?'python_ready':'sftp_ready';
        if (($overview[$ready]??false)===true) return 'ready';
        $state=$states[$component]??'Indeterminado';
        if ($state==='Pacote instalado'&&$component==='sftp-password'
            &&($overview['last'][$component]['status']??null)==='sftp-ready') return 'recover-sftp';
        if ($state==='Pacote instalado') return 'verify';
        if ($state!=='Pacote ausente') return 'unavailable';
        if (($overview['last'][$component]['status']??null)==='plan') return 'resume-plan';
        return 'install';
    }

    public static function validReviewFailure(mixed $reason): bool
    {
        return in_array($reason,['stale-plan','queue','window','qa-state','unknown'],true);
    }

    private static function request(string $operation, array $params,bool $detailed=false): string|array
    {
        $socket=@stream_socket_client('unix:///run/vps-control/agent.sock',$errno,$error,0.5);
        if (!$socket) throw new \RuntimeException('Agente indisponível');
        try {
            stream_set_timeout($socket,2);
            $id=implode('-',array_map(static fn($n)=>bin2hex(random_bytes($n)),[4,2,2,2,6]));
            $frame=json_encode(['version'=>1,'request_id'=>$id,'operation'=>$operation,'params'=>$params===[]?(object)[]:$params],JSON_THROW_ON_ERROR)."\n";
            if (fwrite($socket,$frame)!==strlen($frame)) throw new \RuntimeException();
            $reply=json_decode((string)fgets($socket,8193),true,8);
            if (($reply['version']??null)!==1 || ($reply['request_id']??null)!==$id ||
                ($reply['ok']??false)!==true) throw new \RuntimeException();
            if ($operation==='components.dependencies') {
                if (!is_array($reply['result']??null)) throw new \RuntimeException();
                return $reply['result'];
            }
            $status=$reply['result']['status']??null;
            if (in_array($operation,['components.prepare','components.maintenance'],true)) {
                if ($status!=='queued' || ($reply['result']['request_id']??null)!==$id) throw new \RuntimeException();
                return $id;
            }
            if (!in_array($status,['queued','running','prepared','sftp-ready','python-ready','review-plan','review-cleared','review-refused','refused','review','unknown','plan'],true)) throw new \RuntimeException();
            if ($detailed) return match($status) {
                'plan'=>['status'=>$status,'plan'=>$reply['result']['plan']??null],
                'review-plan'=>['status'=>$status,'review'=>$reply['result']['review']??null],
                'review-refused'=>['status'=>$status,'reason'=>self::validReviewFailure($reply['result']['reason']??null)?$reply['result']['reason']:'unknown'],
                default=>['status'=>$status]};
            if ($status==='plan') throw new \RuntimeException();
            return $status;
        } finally { fclose($socket); }
    }
}
