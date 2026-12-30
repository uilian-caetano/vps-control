<?php
declare(strict_types=1);

use OTPHP\TOTP;
use VpsControl\AdministratorBootstrap as Admin;
use VpsControl\Authentication;
use VpsControl\Mfa;
use VpsControl\PanelDatabase;

require_once __DIR__ . '/../../vendor/autoload.php';
require_once __DIR__ . '/../../src/app/AdministratorBootstrap.php';
require_once __DIR__ . '/../../src/app/Authentication.php';
require_once __DIR__ . '/../../src/app/Mfa.php';

function check(bool $ok, string $message): void
{
    if (!$ok) {
        throw new RuntimeException($message);
    }
}

function start(Authentication $auth, string $password, int $now): array
{
    $anonymous = $auth->startAnonymous($now);
    $next = $auth->signIn($auth->session($anonymous['token'], $now), 'validacao-admin', $password, $now);
    check($next !== null && $next['token'] !== $anonymous['token'], 'Senha válida não rotacionou o token.');
    return $next;
}

umask(0077);
$directory = realpath(sys_get_temp_dir()) . DIRECTORY_SEPARATOR . 'vps-mfa-' . bin2hex(random_bytes(8));
check(mkdir($directory, 0700), 'Diretório temporário indisponível.');
try {
    $path = $directory . DIRECTORY_SEPARATOR . 'panel.sqlite3';
    $password = 'synthetic password for MFA verification';
    $hash = Admin::passwordHash($password);
    Admin::create($path, 'validacao-admin', $hash);
    $database = PanelDatabase::open($path);
    PanelDatabase::migrateSessions($database);
    $legacy = new Authentication($database);
    $now = 30000;
    $legacySession = start($legacy, $password, $now);
    PanelDatabase::migrateMfa($database);
    PanelDatabase::migrateMfa($database);
    check(PanelDatabase::version($database) === 3 &&
        $database->query('SELECT password_hash FROM administrators')->fetchColumn() === $hash &&
        $legacy->session($legacySession['token'], $now) === null, 'Migração alterou o administrador ou manteve login sem MFA.');

    $key = sodium_crypto_aead_xchacha20poly1305_ietf_keygen();
    $mfa = new Mfa($database, $key);
    $auth = new Authentication($database, $mfa);
    $anonRetry=$auth->startAnonymous($now);
    $anonSession=$auth->session($anonRetry['token'],$now);
    $pending=$auth->signIn($anonSession,'validacao-admin',$password,$now,null,$anonRetry['token']);
    check($pending!==null&&$auth->session($anonRetry['token'],$now)===null,'Pré-sessão original não foi revogada.');
    $duplicate=$auth->retryPassword($anonRetry['token'],$anonRetry['csrf_token'],'validacao-admin',$password,$now+1);
    check($duplicate!==null&&$duplicate['token']===$pending['token'],'Reenvio correto não recuperou o mesmo desafio.');
    check($auth->retryPassword($anonRetry['token'],$anonRetry['csrf_token'],'validacao-admin','senha incorreta',$now+1)===null,'Reenvio aceitou senha incorreta.');
    check($auth->retryPassword($anonRetry['token'],str_repeat('0',64),'validacao-admin',$password,$now+1)===null,'Reenvio aceitou CSRF incorreto.');
    check($auth->retryPassword($anonRetry['token'],$anonRetry['csrf_token'],'outra-conta',$password,$now+1)===null,'Reenvio aceitou conta divergente.');
    check($auth->retryPassword($anonRetry['token'],$anonRetry['csrf_token'],'validacao-admin',$password,$now+21)===null,'Reenvio fora da janela aceito.');
    $race=$auth->signIn($anonSession,'validacao-admin',$password,$now+1,null,$anonRetry['token']);
    check($race!==null&&$race['token']===$pending['token'],'Reenvio concorrente gerou outro desafio.');
    $session = $auth->session($pending['token'], $now);
    check($session['administrator_id'] === null, 'Senha isolada criou sessão autenticada.');
    $challenge = $auth->challenge($session, $now);
    $seed = $mfa->enrollment($challenge);
    $totp = TOTP::createFromSecret($seed);
    $wrongKey = new Mfa($database, sodium_crypto_aead_xchacha20poly1305_ietf_keygen());
    try {
        $wrongKey->enrollment($challenge);
        $rejected = false;
    } catch (RuntimeException $error) {
        $rejected = true;
    }
    check($rejected, 'Chave incorreta abriu a semente.');
    check($auth->verifyChallenge($session, $totp->at($now + 60), false, $now) === null,
        'Aceitou TOTP fora da janela.');
    $active = $auth->verifyChallenge($session, $totp->at($now), false, $now);
    check($active !== null && count($active['recovery_codes']) === 8, 'O cadastro não emitiu códigos.');
    check($auth->retryPassword($anonRetry['token'],$anonRetry['csrf_token'],'validacao-admin',$password,$now+1)===null,'Reenvio reviveu desafio consumido.');
    check($auth->verifyChallenge($session, $totp->at($now), false, $now) === null, 'O cadastro pôde ser repetido.');
    $current = $auth->session($active['token'], $now);
    $stepBefore=$database->query('SELECT last_step FROM administrator_totp')->fetchColumn();
    check($mfa->authorizeOperation($current,$now),'Sessão autenticada recusada.');
    check($mfa->authorizeOperation($current,$now),'Operação subsequente exigiu novo código.');
    check(!$mfa->authorizeOperation($session,$now),'Sessão sem MFA autorizada.');
    check(!$mfa->authorizeOperation(array_replace($current,['administrator_id'=>99999]),$now),'Identidade divergente autorizada.');
    check(!$mfa->authorizeOperation($current,$now+86400),'Sessão expirada autorizada.');
    $replacement=$mfa->renewCodes($current,$now);
    check($replacement!==null&&count(array_unique($replacement))===8,'A rotação autenticada não emitiu novos códigos.');
    check($database->query('SELECT last_step FROM administrator_totp')->fetchColumn()===$stepBefore,'Operação consumiu TOTP de login.');
    $now += 30;
    $attempt = start($auth, $password, $now);
    $session = $auth->session($attempt['token'], $now);
    check($auth->verifyChallenge($session, $active['recovery_codes'][0], true, $now) === null,
        'Código revogado ainda funciona.');
    check($auth->verifyChallenge($session, $totp->at($now - 30), false, $now) === null,
        'Código de um passo já usado foi aceito.');
    for ($failure = 0; $failure < 3; $failure++) {
        check($auth->verifyChallenge($session, 'invalid', false, $now) === null, 'Desafio aceitou código inválido.');
    }
    check($auth->session($attempt['token'], $now) === null, 'Quinto erro não invalidou o desafio.');
    $attempt = start($auth, $password, $now);
    $session = $auth->session($attempt['token'], $now);
    check($auth->verifyChallenge($session, $replacement[0], true, $now + 600) === null,
        'Desafio expirado consumiu código.');
    $recovered = $auth->verifyChallenge($session, $replacement[0], true, $now);
    check($recovered !== null, 'Código novo não funcionou.');
    $attempt = start($auth, $password, $now);
    check($auth->verifyChallenge($auth->session($attempt['token'], $now), $replacement[0], true, $now) === null,
        'Código de recuperação foi reutilizado.');
    $events = $database->query('SELECT event FROM administrator_mfa_events ORDER BY id')->fetchAll(PDO::FETCH_COLUMN);
    check($events === ['totp_enrolled', 'recovery_codes_replaced', 'recovery_code_used'], 'Auditoria de MFA incompleta.');

    PanelDatabase::migrateAuthSecurity($database);
    $snapshot = $directory . DIRECTORY_SEPARATOR . 'restored.sqlite3';
    $copy = $database->prepare('VACUUM INTO ?');
    $copy->execute([$snapshot]);
    $copy->closeCursor();
    chmod($snapshot, 0600);
    $restored = PanelDatabase::open($snapshot);
    check(PanelDatabase::version($restored) === 4 && $restored->query('PRAGMA integrity_check')->fetchColumn() === 'ok',
        'A cópia restaurada não passou na verificação de integridade.');

    $newPassword = 'synthetic replacement password after restoring SQLite';
    Mfa::recoverAdministrator($restored, 'validacao-admin', $newPassword, $now);
    $restoredMfa = new Mfa($restored, $key);
    $restoredAuth = new Authentication($restored, $restoredMfa);
    check($restoredAuth->session($recovered['token'], $now) === null &&
        $restoredAuth->session($attempt['token'], $now) === null &&
        (int) $restored->query('SELECT COUNT(*) FROM administrator_totp')->fetchColumn() === 0 &&
        (int) $restored->query('SELECT COUNT(*) FROM administrator_recovery_codes')->fetchColumn() === 0,
        'A recuperação da cópia restaurada manteve sessão, desafio, semente ou código antigo.');
    $anonymous = $restoredAuth->startAnonymous($now);
    check($restoredAuth->signIn($restoredAuth->session($anonymous['token'], $now), 'validacao-admin', $password, $now) === null,
        'A senha antiga ainda funciona na cópia recuperada.');
    $pending = start($restoredAuth, $newPassword, $now);
    $session = $restoredAuth->session($pending['token'], $now);
    $freshSeed = $restoredMfa->enrollment($restoredAuth->challenge($session, $now));
    check($freshSeed !== null && $freshSeed !== $seed, 'A cópia recuperada não exigiu uma semente nova.');
    $active = $restoredAuth->verifyChallenge($session, TOTP::createFromSecret($freshSeed)->at($now), false, $now);
    check($active !== null && count($active['recovery_codes']) === 8 &&
        (int) $restored->query("SELECT COUNT(*) FROM security_audit_events WHERE event = 'cli_recovery'")->fetchColumn() === 1,
        'O novo cadastro na cópia restaurada ou o evento de recuperação falhou.');
    check((new Authentication($database, $mfa))->session($recovered['token'], $now) !== null &&
        $database->query('SELECT password_hash FROM administrators')->fetchColumn() === $hash,
        'A recuperação na cópia alterou o banco original.');

    $copy = $restoredAuth = $restoredMfa = $restored = null;
    $wrongKey = $legacy = $mfa = $auth = $database = null;
    echo "OK migração de MFA, proteção da semente, expiração, limite por desafio, rotação e consumo único.\n";
    echo "OK restauração do SQLite, recuperação do administrador e novo TOTP em cópia isolada.\n";
} finally {
    foreach (glob($directory . DIRECTORY_SEPARATOR . '*') as $file) {
        unlink($file);
    }
    rmdir($directory);
}
