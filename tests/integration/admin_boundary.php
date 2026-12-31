<?php
declare(strict_types=1);
require_once __DIR__.'/../../src/app/AdminBoundary.php';
use VpsControl\AdminBoundary;
$db=new PDO('sqlite::memory:');
$db->exec('CREATE TABLE administrators(id INTEGER PRIMARY KEY); CREATE TABLE administrator_bootstrap(singleton INTEGER PRIMARY KEY)');
function check(bool $ok): void { if (!$ok) throw new RuntimeException('Falha na fronteira administrativa'); }
check(!AdminBoundary::allows($db,['administrator_id'=>1]));
$db->exec('INSERT INTO administrators VALUES(1); INSERT INTO administrator_bootstrap VALUES(1)');
check(AdminBoundary::allows($db,['administrator_id'=>1]));
check(!AdminBoundary::allows($db,['administrator_id'=>2,'role'=>'super_admin']));
check(!AdminBoundary::allows($db,['administrator_id'=>null]));
check(!AdminBoundary::allows($db,['administrator_id'=>'1evil']));
$db->exec('INSERT INTO administrators VALUES(2)');
check(!AdminBoundary::allows($db,['administrator_id'=>1]));
check(!AdminBoundary::allows($db,['administrator_id'=>2]));
echo "OK fronteira administrativa fechada para identidades adicionais\n";
