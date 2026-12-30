<?php
require __DIR__.'/../../src/app/Capacity.php';
use VpsControl\Capacity;
$i=['ram'=>8192,'livre'=>7000,'cpu'=>4,'carga'=>0,'pressao'=>0,'discoLivre'=>20000,
    'inodes'=>9000,'sistema'=>'debian','versao'=>'13','portas'=>[]];
function checkCapacity($ok){ if (!$ok) throw new RuntimeException('Falha na política de capacidade'); }
checkCapacity(!Capacity::plan($i)['selecao']);
checkCapacity(!in_array('mariadb',Capacity::plan($i,2)['selecao']));
checkCapacity(in_array('mariadb',Capacity::plan($i,3)['selecao']));
checkCapacity(Capacity::plan($i,4,['mysql','mariadb'])['bloqueios']);
checkCapacity(!in_array('mysql',Capacity::plan($i,5)['selecao']));
foreach ([3,5] as $mode) {
    $low=Capacity::plan(array_replace($i,['ram'=>2048,'livre'=>750]),$mode);
    checkCapacity($low['margemRam']>=0 && isset($low['excluidos']['certbot']));
}
$custom=Capacity::plan(array_replace($i,['discoLivre'=>1600]),4,['python']);
checkCapacity($custom['margemDisco']<0 && $custom['bloqueios']);
checkCapacity(isset(Capacity::plan($i,5)['excluidos']['email']));
checkCapacity(Capacity::plan($i,4,['mysql'])['bloqueios']);
$live=array_replace($i,['portas'=>[18443,3306]]);
$extra=Capacity::additions($live,['python','python']);
checkCapacity($extra['selecao']===['python'] && $extra['ramEstimada']===192 && $extra['discoEstimado']===350 && !$extra['bloqueios']);
checkCapacity(Capacity::additions($live,['mariadb'])['bloqueios']);
checkCapacity(Capacity::additions($live,['mariadb'])['componentes']['mariadb']['porta']===0);
checkCapacity(Capacity::plan($i)['componentes']['redis']['porta']===0);
checkCapacity(count($extra['recomendacoes'])===1);
foreach ([['painel'],['php-fpm'],[['python']],['unknown']] as $bad) {
    try { Capacity::additions($live,$bad); checkCapacity(false); } catch (InvalidArgumentException) {}
}
$lite=array_replace($i,['ram'=>963,'livre'=>900]);
$liteReport=Capacity::plan($lite);
checkCapacity($liteReport['perfil']==='Lite' && $liteReport['componentes']['mariadb']['classe']==='Incompatível');
checkCapacity(count(array_filter($liteReport['recomendacoes'],static fn($x)=>str_contains($x,'um domínio principal')&&str_contains($x,'subdomínios pelo prefixo')))===1);
checkCapacity(in_array('MariaDB requer pelo menos 1800 MiB de RAM total',Capacity::additions($lite,['mariadb'])['bloqueios'],true));
checkCapacity(!in_array('mariadb',Capacity::plan($lite,5)['selecao'],true));
checkCapacity(Capacity::plan($lite,5)['excluidos']['mariadb']==='MariaDB requer pelo menos 1800 MiB de RAM total');
$essential=Capacity::plan($i,2);
checkCapacity(Capacity::sameEssentialPlan($essential,Capacity::plan(array_replace($i,['livre'=>6999]),2)));
checkCapacity(!Capacity::sameEssentialPlan($essential,Capacity::plan(array_replace($i,['portas'=>[18443]]),2)));
checkCapacity(!Capacity::sameEssentialPlan($essential,Capacity::plan($i,3)));
$i['livre']=100;
checkCapacity(!Capacity::sameEssentialPlan($essential,Capacity::plan($i,2)));
checkCapacity(Capacity::plan($i,2)['bloqueios']);
echo "OK capacidade\n";
