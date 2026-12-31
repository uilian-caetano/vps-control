<?php
if (PHP_SAPI !== 'cli') exit(1);
require __DIR__.'/../app/Capacity.php';
use VpsControl\Capacity;
if (!preg_match('/^[1-5]$/D',$argv[1]??'')) exit(2);
try {
    $plan=Capacity::plan(Capacity::inventory(),(int)$argv[1],array_slice($argv,2));
    echo json_encode($plan,JSON_PRETTY_PRINT|JSON_UNESCAPED_UNICODE|JSON_THROW_ON_ERROR), PHP_EOL;
    if (getenv('VPS_PLAN_JSON')==='1') exit($plan['bloqueios'] ? 1 : 0);
    echo "Somente análise e simulação em MiB. Nenhuma alteração aplicada.\n";
    exit($plan['bloqueios'] ? 1 : 0);
} catch (InvalidArgumentException $e) {fwrite(STDERR,$e->getMessage()); exit(2);}
