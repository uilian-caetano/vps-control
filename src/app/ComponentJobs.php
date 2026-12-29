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
        return $value;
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

    private static function request(string $operation, array $params,bool $detailed=false): string|array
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
            if (in_array($operation,['components.prepare','components.maintenance'],true)) {
                if ($status!=='queued' || ($reply['result']['request_id']??null)!==$id) throw new \RuntimeException();
                return $id;
            }
            if (!in_array($status,['queued','running','prepared','sftp-ready','python-ready','refused','review','unknown','plan'],true)) throw new \RuntimeException();
            if ($detailed) return $status==='plan'?['status'=>$status,'plan'=>$reply['result']['plan']??null]:['status'=>$status];
            if ($status==='plan') throw new \RuntimeException();
            return $status;
        } finally { fclose($socket); }
    }
}
