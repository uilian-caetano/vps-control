<?php
if (PHP_SAPI !== 'cli') exit(1);
require __DIR__.'/../app/Capacity.php';
use VpsControl\Capacity;
if (!preg_match('/^[1-5]$/D',$argv[1]??'')) exit(2);
try {
    $apply=array_slice($argv,1)===['2','--confirm-essential'];
    if ($apply) array_pop($argv);
    $plan=Capacity::plan(Capacity::inventory(),(int)$argv[1],array_slice($argv,2));
    echo json_encode($plan,JSON_PRETTY_PRINT|JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR), PHP_EOL;
    if ($apply) {
        if ($plan['bloqueios'] || !stream_isatty(STDIN)) exit(1);
        echo "Instalar painel HTTPS em 127.0.0.1:18443, administrador admin-vps, inventário, serviços e timers de coleta e auditoria.\n";
        echo "Requer agente e pacotes preparados. Falha na ativação interrompe serviços e mantém os dados.\n";
        echo "Digite INSTALAR ESSENCIAL para confirmar: ";
        if (trim((string)fgets(STDIN))!=='INSTALAR ESSENCIAL') exit(1);
        $current=Capacity::plan(Capacity::inventory(),2);
        if (!Capacity::sameEssentialPlan($plan,$current)) {
            fwrite(STDERR,"Plano alterado ou bloqueado. Analise novamente.\n");
            exit(1);
        }
        exit(0);
    }
    echo "Somente análise e simulação em MiB. Nenhuma alteração aplicada.\n";
    exit($plan['bloqueios'] ? 1 : 0);
} catch (InvalidArgumentException $e) {fwrite(STDERR,$e->getMessage()); exit(2);}
