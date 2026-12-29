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
checkCapacity(count($extra['recomendacoes'])===1);
foreach ([['painel'],['php-fpm'],[['python']],['unknown']] as $bad) {
    try { Capacity::additions($live,$bad); checkCapacity(false); } catch (InvalidArgumentException) {}
}
$essential=Capacity::plan($i,2);
checkCapacity(Capacity::sameEssentialPlan($essential,Capacity::plan(array_replace($i,['livre'=>6999]),2)));
checkCapacity(!Capacity::sameEssentialPlan($essential,Capacity::plan(array_replace($i,['portas'=>[18443]]),2)));
checkCapacity(!Capacity::sameEssentialPlan($essential,Capacity::plan($i,3)));
$i['livre']=100;
checkCapacity(!Capacity::sameEssentialPlan($essential,Capacity::plan($i,2)));
checkCapacity(Capacity::plan($i,2)['bloqueios']);
echo "OK capacidade\n";
