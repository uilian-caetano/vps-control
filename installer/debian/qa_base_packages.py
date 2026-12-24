"""Install only non-daemon Debian 13 QA base packages after a provider snapshot.

No SSH, firewall, Nginx, PHP-FPM, DNS or panel configuration is changed here.
Full package rollback relies on the provider snapshot, never on apt autoremove.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess


PACKAGES = ('ca-certificates', 'git', 'python3', 'php8.4-cli', 'php8.4-sqlite3', 'sqlite3')
PROTECTED = frozenset({'openssh-server', 'nginx', 'php8.4-fpm', 'certbot', 'systemd', 'nftables'})
BACKUP = Path('/var/backups/vps-control-qa-base-000040')
MANIFEST = BACKUP / 'manifest.json'
APT_LOG = BACKUP / 'apt-install.log'
SSH_CONFIG = Path('/etc/ssh/sshd_config')


def require(value, message):
    if not value:
        raise RuntimeError(message)


def run(*args, timeout=30, env=None):
    return subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          check=False, timeout=timeout, env=env)


def sha(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def installed(package):
    result = run('/usr/bin/dpkg-query', '-W', '-f=${db:Status-Status} ${Version}', package)
    return result.stdout.strip() if result.returncode == 0 else 'absent'


def service_active(unit):
    result = run('/usr/bin/systemctl', 'is-active', unit)
    return result.returncode == 0 and result.stdout.strip() == 'active'


def listeners():
    result = run('/usr/bin/ss', '-H', '-ltn')
    require(result.returncode == 0, 'não foi possível verificar listeners')
    values = set()
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 4:
            for port in (80, 443):
                if fields[3].endswith(':' + str(port)):
                    values.add(port)
    return sorted(values)


def validate_simulation(output):
    """Reject package removal and changes to SSH, firewall or web daemons."""
    if not isinstance(output, str):
        raise ValueError('simulação APT inválida')
    planned = []
    for line in output.splitlines():
        match = re.match(r'^(Inst|Remv)\s+(\S+)(?:\s|$)', line)
        if match:
            action, package = match.groups()
            planned.append((action, package))
            if action == 'Remv' or package in PROTECTED:
                raise ValueError('plano APT altera pacote protegido: ' + package)
    if not planned:
        # Already installed is valid, but only if the caller separately verifies it.
        return ()
    return tuple(planned)


def common_checks():
    require(os.geteuid() == 0, 'requer root na VPS de QA')
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    require(release.get('ID', '').strip('"') == 'debian' and release.get('VERSION_ID', '').strip('"') == '13',
            'requer Debian 13')
    require(service_active('ssh.service'), 'SSH não está ativo')
    require(SSH_CONFIG.is_file() and not SSH_CONFIG.is_symlink(), 'configuração SSH divergente')
    require(not listeners(), 'porta 80 ou 443 ocupada; pare e revise')
    for unit in ('nginx.service', 'php8.4-fpm.service'):
        require(not service_active(unit), 'serviço web já ativo: ' + unit)


def write_manifest(record):
    require(not BACKUP.exists() and not BACKUP.is_symlink(), 'backup QA já existe; pare e revise')
    BACKUP.mkdir(mode=0o700)
    data = (json.dumps(record, sort_keys=True, indent=2) + '\n').encode('utf-8')
    fd = os.open(MANIFEST, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb', closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(fd)


def read_manifest():
    info = BACKUP.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
            'diretório de backup inseguro')
    info = MANIFEST.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1 and
            stat.S_IMODE(info.st_mode) == 0o600, 'manifesto de backup inseguro')
    record = json.loads(MANIFEST.read_text(encoding='utf-8'))
    require(record.get('packages') == list(PACKAGES), 'manifesto QA divergente')
    require(isinstance(record.get('ssh_sha256'), str) and
            re.fullmatch(r'[0-9a-f]{64}', record['ssh_sha256']), 'hash SSH inválido no manifesto')
    require(isinstance(record.get('before'), dict) and set(record['before']) == set(PACKAGES),
            'estado anterior incompleto no manifesto')
    return record


def verify():
    common_checks()
    record = read_manifest()
    require(sha(SSH_CONFIG) == record['ssh_sha256'], 'configuração SSH alterada')
    for package in PACKAGES:
        require(installed(package).startswith('installed '), 'pacote ausente: ' + package)
    print('OK SSH ativo e configuração preservada; portas 80/443 livres.', flush=True)
    for package in PACKAGES:
        print('OK', package, installed(package), flush=True)
    print('RESULTADO: base QA instalada; SSH íntegro e serviços web sem ativação.', flush=True)


def simulate():
    simulation = run('/usr/bin/apt-get', '-s', '--no-install-recommends', 'install', *PACKAGES, timeout=40)
    require(simulation.returncode == 0, 'simulação APT falhou: ' + simulation.stdout[-1000:])
    changes = validate_simulation(simulation.stdout)
    if not changes:
        require(all(installed(package).startswith('installed ') for package in PACKAGES),
                'simulação vazia com pacotes ausentes')
    return changes


def apply_packages():
    require(not APT_LOG.exists() and not APT_LOG.is_symlink(), 'log APT já existe; pare e revise')
    fd = os.open(APT_LOG, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
        environment = dict(os.environ, DEBIAN_FRONTEND='noninteractive')
        try:
            result = run('/usr/bin/apt-get', '-y', '--no-remove', '--no-install-recommends',
                         '-o', 'Dpkg::Options::=--force-confold', 'install', *PACKAGES,
                         timeout=900, env=environment)
            output = result.stdout
            code = result.returncode
        except subprocess.TimeoutExpired as error:
            output = error.stdout or b''
            if isinstance(output, bytes):
                output = output.decode('utf-8', errors='replace')
            output += '\nFALHA: tempo limite do APT\n'
            code = 124
        with os.fdopen(fd, 'w', encoding='utf-8', closefd=False) as log:
            log.write(output)
            log.flush()
            os.fsync(log.fileno())
    finally:
        os.close(fd)
    require(code == 0, 'APT falhou; saída integral em ' + str(APT_LOG) + '; últimas linhas: ' +
            '\n'.join(output.splitlines()[-12:]))
    verify()


def install(snapshot_confirmed):
    require(snapshot_confirmed, 'crie snapshot pelo provedor antes de instalar')
    common_checks()
    require(not BACKUP.exists() and not BACKUP.is_symlink(), 'backup QA já existe; use resume após conferir o manifesto')
    changes = simulate()
    record = {'packages': list(PACKAGES), 'before': {name: installed(name) for name in PACKAGES},
              'ssh_sha256': sha(SSH_CONFIG), 'planned': changes}
    write_manifest(record)
    print('OK backup privado do estado anterior em', BACKUP, flush=True)
    apply_packages()


def resume(snapshot_confirmed):
    require(snapshot_confirmed, 'confirme que o snapshot do provedor permanece disponível')
    common_checks()
    record = read_manifest()
    require(sha(SSH_CONFIG) == record['ssh_sha256'], 'configuração SSH alterada desde o backup')
    simulate()
    print('OK manifesto existente e SSH conferidos; retomando pacotes base.', flush=True)
    apply_packages()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('install', 'resume', 'verify'))
    parser.add_argument('--snapshot-confirmed', action='store_true')
    args = parser.parse_args()
    if args.action == 'install':
        install(args.snapshot_confirmed)
    elif args.action == 'resume':
        resume(args.snapshot_confirmed)
    else:
        verify()


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        raise SystemExit('FALHA: ' + str(error)) from None
