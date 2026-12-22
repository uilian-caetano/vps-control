<?php
declare(strict_types=1);

use VpsControl\AdministratorBootstrap;

if (PHP_SAPI !== 'cli') {
    exit(1);
}

ini_set('display_errors', 'stderr');
require_once __DIR__ . '/../app/AdministratorBootstrap.php';

function askPassword(string $prompt): string
{
    $process = proc_open(
        ['/usr/bin/systemd-ask-password', '--echo=no', '--timeout=120', '--emoji=no', '-n', $prompt],
        [0 => STDIN, 1 => ['pipe', 'w'], 2 => STDERR],
        $pipes,
        null,
        ['PATH' => '/usr/bin:/bin', 'TERM' => getenv('TERM') ?: 'dumb', 'LANG' => 'C.UTF-8'],
    );
    if (!is_resource($process)) {
        throw new RuntimeException('Não foi possível abrir a leitura protegida da senha.');
    }

    $password = stream_get_contents($pipes[1]);
    fclose($pipes[1]);
    if (proc_close($process) !== 0 || $password === false || $password === '') {
        throw new DomainException('Leitura de senha cancelada ou sem valor.');
    }

    return $password;
}

try {
    $database = $argv[1] ?? '';
    $username = $argv[2] ?? '';
    if ($argc !== 3 || $database === '' || $username === '') {
        fwrite(STDERR, "Uso: php create-first-admin.php /caminho/privado/panel.sqlite3 usuario\n");
        exit(2);
    }
    $panelAccount = function_exists('posix_getpwnam') ? posix_getpwnam('vps-control-panel') : false;
    if ($panelAccount === false || $panelAccount['uid'] === 0 ||
        $panelAccount['uid'] !== posix_geteuid() || !stream_isatty(STDIN)) {
        throw new DomainException('Execute em um terminal Debian como vps-control-panel, sem usar root no PHP.');
    }

    $terminal = @fopen('/dev/tty', 'r');
    if ($terminal === false) {
        throw new DomainException('Não foi possível confirmar um terminal interativo local.');
    }
    fclose($terminal);

    umask(0077);
    AdministratorBootstrap::username($username);
    AdministratorBootstrap::checkAvailable($database);
    $password = askPassword('Senha do primeiro administrador:');
    $confirmation = askPassword('Confirme a senha:');
    if (!hash_equals($password, $confirmation)) {
        throw new DomainException('As senhas informadas são diferentes.');
    }

    $hash = AdministratorBootstrap::passwordHash($password);
    unset($password, $confirmation);
    AdministratorBootstrap::create($database, $username, $hash);
    unset($hash);
    fwrite(STDOUT, "OK primeiro administrador criado.\n");
} catch (DomainException $error) {
    fwrite(STDERR, 'ERRO ' . $error->getMessage() . PHP_EOL);
    exit(1);
} catch (Throwable $error) {
    fwrite(STDERR, "ERRO não foi possível concluir o bootstrap. Confira o SQLite, Argon2id e as permissões locais.\n");
    exit(1);
}
