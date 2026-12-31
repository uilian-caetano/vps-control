<?php
declare(strict_types=1);
namespace VpsControl;

final class Capacity
{
    // MiB adicionais estimados de RAM e disco, portas e dependências.
    const ITEMS = [
        'painel'=>[100,180,18443,['nginx','php-fpm','sqlite','agente']],
        'nginx'=>[20,30,0,[]], 'php-fpm'=>[80,100,0,[]],
        'sqlite'=>[10,20,0,[]], 'agente'=>[32,30,0,[]],
        'python'=>[192,350,0,['nginx']], 'mariadb'=>[350,700,3306,[]],
        'mysql'=>[600,900,3306,[]], 'redis'=>[128,50,6379,[]],
        'email'=>[512,1024,25,[]], 'certbot'=>[128,180,80,['nginx']]
    ];

    public static function sameEssentialPlan(array $before, array $after): bool
    {
        foreach ([$before,$after] as $plan) {
            if (($plan['bloqueios']??null)!==[] ||
                $plan!==self::plan($plan['inventario'],2)) return false;
        }
        foreach (['perfil','selecao','ramEstimada','discoEstimado','reservaMiB'] as $key) {
            if ($before[$key]!==$after[$key]) return false;
        }
        return true;
    }

    public static function additions(array $inventory, array $choices): array
    {
        $optional=array_diff(array_keys(self::ITEMS),['painel',...self::ITEMS['painel'][3]]);
        foreach ($choices as $choice) {
            if (!is_string($choice) || !in_array($choice,$optional,true)) {
                throw new \InvalidArgumentException('Componente inválido');
            }
        }
        return self::plan($inventory,4,array_values(array_unique($choices)),true);
    }

    public static function suggestions(array $inventory, int $budget): array
    {
        $tips=[];
        if ($inventory['ram']<1800) {
            $tips[]='Perfil leve: comece com um domínio principal e SQLite. Cadastre subdomínios pelo prefixo; cada site tem conta e pasta isoladas. Um segundo domínio ou novos subdomínios dependem da verificação real de memória, não apenas da quantidade de endereços.';
            $tips[]='MariaDB requer pelo menos 1800 MiB de RAM total, além da margem disponível. Não ative bancos ou runtimes opcionais sem conferir os recursos atuais.';
        }
        if ($budget<256 || $inventory['pressao']>=10) {
            $tips[]='Mantenha PHP-FPM sob demanda e revise o número de processos Python antes de ampliar serviços.';
        }
        if (($inventory['swap']??null)===0 && $inventory['ram']<2048) {
            $tips[]='Avalie uma área de swap para absorver picos de memória.';
        }
        if ($inventory['discoLivre']<2048 || $inventory['inodes']<8192) {
            $tips[]='Confira a retenção de logs e backups e avalie expandir o disco.';
        }
        if (in_array(3306,$inventory['portas'],true)) {
            $tips[]='Verifique o serviço existente na porta 3306 antes de instalar outro banco.';
        }
        if ($inventory['carga']>max(1,$inventory['cpu'])*1.5) {
            $tips[]='Revise tarefas simultâneas e repita a análise fora do horário de pico.';
        }
        return $tips;
    }

    public static function componentStates(): array
    {
        $labels=['active'=>'Ativo','inactive'=>'Inativo','masked'=>'Bloqueado pelo systemd',
            'failed'=>'Falha','installed'=>'Pacote instalado','absent'=>'Pacote ausente','unknown'=>'Indeterminado'];
        $result=array_fill_keys(array_keys(self::ITEMS),'Indeterminado');
        $result['sftp-password']='Indeterminado';
        $stream=@stream_socket_client('unix:///run/vps-control/agent.sock',$errno,$error,0.3);
        if (!$stream) return $result;
        try {
            stream_set_timeout($stream,2);
            $id=implode('-',array_map(static fn($n)=>bin2hex(random_bytes($n)),[4,2,2,2,6]));
            $frame=json_encode(['version'=>1,'request_id'=>$id,'operation'=>'components.inventory',
                'params'=>(object)[]],JSON_THROW_ON_ERROR)."\n";
            if (@fwrite($stream,$frame)!==strlen($frame)) return $result;
            $reply=json_decode((string)@fgets($stream,8193),true,8);
            if (($reply['version']??null)!==1 || ($reply['request_id']??null)!==$id ||
                ($reply['ok']??false)!==true || !is_array($reply['result']??null)) return $result;
            foreach ($reply['result'] as $key=>$state) {
                if (isset($result[$key]) && is_string($state) && isset($labels[$state])) $result[$key]=$labels[$state];
            }
            $result['agente']='Ativo';
            $result['painel']='Ativo';
            return $result;
        } finally {
            fclose($stream);
        }
    }

    public static function inventory(): array
    {
        $read=static fn($p)=>@file_get_contents($p) ?: '';
        $os=parse_ini_string($read('/etc/os-release'),false,INI_SCANNER_RAW) ?: [];
        preg_match_all('/^(\w+):\s+(\d+) kB/m',$read('/proc/meminfo'),$m);
        $mem=array_combine($m[1],$m[2]);
        $mb=static fn($k)=>intdiv((int)($mem[$k]??0),1024);
        $total=$mb('MemTotal');
        $free=$mb('MemAvailable');
        $limit=trim($read('/sys/fs/cgroup/memory.max'));
        $used=trim($read('/sys/fs/cgroup/memory.current'));
        if (ctype_digit($limit)) {
            $total=min($total,intdiv((int)$limit,1048576));
            $free=ctype_digit($used)?min($free,max(0,intdiv((int)$limit-(int)$used,1048576))):0;
        }
        preg_match('/^some avg10=([\d.]+)/m',$read('/proc/pressure/memory'),$psi);
        $ports=[];
        foreach (['tcp','tcp6'] as $name) {
            preg_match_all('/^\s*\d+: \w+:(\w+) \S+ 0A/m',$read('/proc/net/'.$name),$matches);
            foreach ($matches[1] as $hex) $ports[]=hexdec($hex);
        }
        $cpu=preg_match_all('/^processor\s*:/m',$read('/proc/cpuinfo'));
        $disk=(int)(@disk_free_space('/')/1048576);
        $inodes=null;
        if (function_exists('exec')) {
            exec('/usr/bin/df -Pi / 2>/dev/null',$lines,$rc);
            if (!$rc) $inodes=(int)(preg_split('/\s+/',trim(end($lines)))[3]??0);
        }
        return ['sistema'=>$os['ID']??'', 'versao'=>$os['VERSION_ID']??'', 'arquitetura'=>php_uname('m'),
            'cpu'=>$cpu,'carga'=>sys_getloadavg()[0]??null,'ram'=>$total,'livre'=>$free,
            'swap'=>$mb('SwapTotal'),'swapLivre'=>$mb('SwapFree'),'pressao'=>(float)($psi[1]??0),
            'discoLivre'=>$disk,'inodes'=>$inodes,'portas'=>array_values(array_unique($ports)),
            'painel'=>is_dir('/opt/vps-control-panel')];
    }

    public static function plan(array $i,int $mode=1,array $choices=[],bool $additional=false): array
    {
        if ($mode<1 || $mode>5 || array_diff($choices,array_keys(self::ITEMS))) throw new \InvalidArgumentException('Seleção inválida');
        $reserve=max(192,(int)ceil($i['ram']*.2));
        $budget=$i['livre']-$reserve;
        $disk=$i['discoLivre']-1024;
        $stress=$i['pressao']>=10 || $i['carga']>max(1,$i['cpu'])*1.5;
        $profile=match(true){
            $stress=>'Lite',
            $i['ram']>=7500 && $budget>=4096 && $i['cpu']>=4=>'Advanced',
            $i['ram']>=3750 && $budget>=2048 && $i['cpu']>=2=>'Complete',
            $i['ram']>=1800 && $budget>=900=>'Standard',default=>'Lite'};
        $blocked=[];
        if ($i['sistema']!=='debian'||(string)$i['versao']!=='13') $blocked[]='Requer Debian 13';
        if ($i['inodes']<4096 || $i['pressao']>=30 || !$i['cpu']) $blocked[]='Capacidade crítica ou desconhecida';
        $present=$additional ? ['painel',...self::ITEMS['painel'][3]] : [];
        $selected=[]; $catalog=[]; $excluded=[]; $ram=0; $space=0;
        $add=function($name) use (&$add,&$selected,&$ram,&$space,$present) {
            if (in_array($name,$present,true)) return;
            if (isset($selected[$name])) return;
            [$r,$d,,$deps]=self::ITEMS[$name];
            foreach ($deps as $dep) $add($dep);
            $selected[$name]=true; $ram+=$r; $space+=$d;
        };
        if ($mode!==1) $add('painel');
        foreach (self::ITEMS as $name=>[$r,$d,$port,$deps]) {
            $essential=$name==='painel'||in_array($name,self::ITEMS['painel'][3],true);
            $busy=$port && in_array($port,$i['portas'],true);
            $status=match(true){
                $additional && $essential=>'Essencial',
                $busy=>'Incompatível',
                $name==='mariadb' && $i['ram']<1800=>'Incompatível',
                $r>$budget || $d>$disk=>'Incompatível',
                $essential=>'Essencial',
                $stress || $r*2>$budget=>'Não recomendado',
                $name==='mysql'||$name==='email'=>'Compatível com ressalvas',
                $name==='certbot'||($profile!=='Lite' && $name==='mariadb')=>'Recomendado',
                default=>'Compatível'};
            // An existing TCP listener remains a hard collision, but CDNS MariaDB/Redis do not expose that port.
            $displayPort=in_array($name,['mariadb','redis'],true)?0:$port;
            $catalog[$name]=['classe'=>$status,'ocupada'=>(bool)$busy,'ram'=>$r,'disco'=>$d,'porta'=>$displayPort,'dependencias'=>$deps];
            if ($mode===4 && in_array($name,$choices,true)) $add($name);
            if (!$essential && ($mode===5 || ($mode===3 && $status==='Recomendado'))) {
                $reason=match(true) {
                    $busy=>'Porta ocupada',
                    $name==='mariadb' && $i['ram']<1800=>'MariaDB requer pelo menos 1800 MiB de RAM total',
                    in_array($name,['mysql','email'],true)=>'Instalador pendente',
                    $ram+$r>$budget=>'RAM insuficiente para o conjunto',
                    $space+$d>$disk=>'Disco insuficiente para o conjunto',
                    default=>null
                };
                if ($reason===null) $add($name);
                else $excluded[$name]=$reason;
            }
            if ($mode===4 && isset($selected[$name]) && in_array($name,['mysql','email'],true)) {
                $blocked[]=$name.' ainda não possui instalador disponível';
            }
            if ($name==='mariadb' && $i['ram']<1800 && isset($selected[$name])) $blocked[]='MariaDB requer pelo menos 1800 MiB de RAM total';
            if ($busy && isset($selected[$name])) $blocked[]=$name.' requer revisão da porta '.$port;
        }
        if (isset($selected['mysql'],$selected['mariadb'])) $blocked[]='Escolha apenas um banco MariaDB ou MySQL';
        if ($ram>$budget || $space>$disk) $blocked[]='Margem insuficiente após reserva de segurança';
        return ['recomendacoes'=>self::suggestions($i,$budget-$ram),'inventario'=>$i,'perfil'=>$profile,'reservaMiB'=>$reserve,'componentes'=>$catalog,
            'selecao'=>array_keys($selected),'excluidos'=>$excluded,'ramEstimada'=>$ram,'discoEstimado'=>$space,
            'margemRam'=>$budget-$ram,'margemDisco'=>$disk-$space,'bloqueios'=>$blocked];
    }
}
