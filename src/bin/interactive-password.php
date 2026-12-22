<?php
declare(strict_types=1);

function requirePanelAccount(): void
{
    $account = function_exists('posix_getpwnam') ? posix_getpwnam('vps-control-panel') : false;
    if ($account === false || $account['uid'] === 0 || $account['uid'] !== posix_geteuid()) {
        throw new DomainException('Execute como vps-control-panel, sem usar root no PHP.');
    }
}

function requirePanelTerminal(): void
{
    requirePanelAccount();
    $terminal = stream_isatty(STDIN) ? @fopen('/dev/tty', 'r') : false;
    if ($terminal === false) {
        throw new DomainException('Execute em um terminal Debian interativo.');
    }
    fclose($terminal);
}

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

function confirmedPassword(string $prompt): string
{
    $password = askPassword($prompt);
    if (!hash_equals($password, askPassword('Confirme a senha:'))) {
        throw new DomainException('As senhas informadas são diferentes.');
    }
    return $password;
}
