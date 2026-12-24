"""Install a challenge-only HTTP virtual host on a fresh Debian 13 QA VPS.

No certificate is requested here. Only this Nginx instance binds public port 80;
the administrative panel remains on loopback. Full package rollback uses the
provider snapshot, while this file supports rollback of its own Nginx objects.
"""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_acme_plan import plan
from site_dns import lookup
from site_specs import SiteSpec


BACKUP_ROOT = Path('/var/backups/vps-control-qa-acme-http')
AVAILABLE = Path('/etc/nginx/sites-available')
ENABLED = Path('/etc/nginx/sites-enabled')
DEFAULT = ENABLED / 'default'
DEFAULT_TARGETS = {'/etc/nginx/sites-available/default', '../sites-available/default'}


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args):
    return subprocess.run(args, check=True, timeout=30, capture_output=True, text=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def paths(site):
    name = 'vps-control-acme-' + site.slug + '.conf'
    return AVAILABLE / name, ENABLED / name, BACKUP_ROOT / site.slug


def default_state():
    if not os.path.lexists(DEFAULT):
        return {'default': 'absent'}
    need(DEFAULT.is_symlink() and os.readlink(DEFAULT) in DEFAULT_TARGETS,
         'site padrão divergente')
    return {'default': 'symlink', 'target': os.readlink(DEFAULT)}


def host_check(site, expected_ip):
    need(os.geteuid() == 0, 'requer root')
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    need(release.get('ID', '').strip('"') == 'debian' and release.get('VERSION_ID', '').strip('"') == '13',
         'requer Debian 13')
    for unit in ('ssh.service', 'vps-control-panel-web.service', 'vps-control-panel-fpm.service'):
        need(run('/usr/bin/systemctl', 'is-active', unit).stdout.strip() == 'active', unit + ' inativo')
    nginx = subprocess.run(['/usr/bin/systemctl', 'is-active', 'nginx.service'],
                           capture_output=True, text=True, timeout=10)
    need(nginx.stdout.strip() in {'inactive', 'failed'}, 'Nginx padrão já está ativo ou divergente')
    with socket.socket() as sock:
        sock.bind(('0.0.0.0', 80))
    dns = lookup(site)
    approved = plan(site, {expected_ip}, dns, 'qa@cdns.dev.br')
    return approved


def regular(path, *, mode=None):
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 0,
         'arquivo divergente: ' + str(path))
    if mode is not None:
        need(stat.S_IMODE(info.st_mode) == mode, 'modo divergente: ' + str(path))
    return path.read_bytes()


def safe_directory(path):
    info = path.lstat()
    need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not stat.S_IMODE(info.st_mode) & 0o022,
         'diretório inseguro: ' + str(path))


def manifest(backup):
    info = backup.lstat()
    need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
         'backup inseguro')
    data = json.loads(regular(backup / 'manifest.json', mode=0o600))
    validate_manifest(data)
    return data


def validate_manifest(data):
    required = {'slug', 'domain', 'expected_ip', 'config_sha256', 'default'}
    need(isinstance(data, dict) and set(data) in (required, required | {'target'}) and
         (data['default'] == 'absent' and 'target' not in data or
          data['default'] == 'symlink' and data.get('target') in DEFAULT_TARGETS) and
         isinstance(data['config_sha256'], str) and len(data['config_sha256']) == 64,
         'manifesto divergente')


def write_new(path, data, mode):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(path, flags, mode)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb', closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(fd)


def install(site, expected_ip):
    approved = host_check(site, expected_ip)
    config, enabled, backup = paths(site)
    need(not os.path.lexists(config) and not os.path.lexists(enabled) and
         not os.path.lexists(backup) and not os.path.lexists(Path(approved.webroot)),
         'destino ocupado')
    need(AVAILABLE.is_dir() and ENABLED.is_dir() and not AVAILABLE.is_symlink() and
         not ENABLED.is_symlink(), 'árvore Nginx divergente')
    safe_directory(AVAILABLE)
    safe_directory(ENABLED)
    webroot = Path(approved.webroot)
    for parent in (webroot.parent.parent, webroot.parent):
        if os.path.lexists(parent):
            safe_directory(parent)
    previous = default_state()
    BACKUP_ROOT.mkdir(mode=0o700, exist_ok=True)
    root_info = BACKUP_ROOT.lstat()
    need(stat.S_ISDIR(root_info.st_mode) and root_info.st_uid == 0 and
         stat.S_IMODE(root_info.st_mode) == 0o700, 'raiz de backup insegura')
    backup.mkdir(mode=0o700)
    data = approved.server.encode('ascii')
    record = {'slug': site.slug, 'domain': site.domain, 'expected_ip': expected_ip,
              'config_sha256': sha(data), **previous}
    write_new(backup / 'manifest.json', (json.dumps(record, sort_keys=True) + '\n').encode(), 0o600)
    webroot.mkdir(parents=True, mode=0o755)
    safe_directory(webroot)
    (webroot / '.well-known').mkdir(mode=0o755)
    challenge = webroot / '.well-known/acme-challenge'
    challenge.mkdir(mode=0o755)
    write_new(config, data, 0o644)
    os.symlink(str(config), enabled)
    if previous['default'] == 'symlink':
        DEFAULT.unlink()
    try:
        run('/usr/sbin/nginx', '-t')
        run('/usr/bin/systemctl', 'enable', '--now', 'nginx.service')
        verify(site)
        write_new(challenge / 'vps-control-external-probe', b'qa-external-ready\n', 0o644)
    except Exception:
        run('/usr/bin/systemctl', 'disable', '--now', 'nginx.service')
        if enabled.is_symlink() and os.readlink(enabled) == str(config):
            enabled.unlink()
        if config.is_file() and sha(config.read_bytes()) == sha(data):
            config.unlink()
        if previous['default'] == 'symlink' and not os.path.lexists(DEFAULT):
            os.symlink(previous['target'], DEFAULT)
        raise
    print('RESULTADO: desafio HTTP-01 ativo na porta 80; painel permanece em loopback.', flush=True)


def verify(site):
    config, enabled, backup = paths(site)
    record = manifest(backup)
    need(record['slug'] == site.slug and record['domain'] == site.domain, 'site divergente')
    need(sha(regular(config, mode=0o644)) == record['config_sha256'], 'configuração alterada')
    need(enabled.is_symlink() and os.readlink(enabled) == str(config), 'vínculo Nginx divergente')
    need(not os.path.lexists(DEFAULT), 'site padrão ativo')
    need(run('/usr/bin/systemctl', 'is-active', 'nginx.service').stdout.strip() == 'active', 'Nginx inativo')
    need(run('/usr/bin/systemctl', 'is-active', 'vps-control-panel-web.service').stdout.strip() == 'active',
         'painel inativo')
    run('/usr/sbin/nginx', '-t')
    token = 'vps-control-qa-probe'
    probe = Path('/var/lib/vps-control-acme/challenges') / site.slug / '.well-known/acme-challenge' / token
    write_new(probe, b'qa-ready\n', 0o644)
    try:
        connection = http.client.HTTPConnection('127.0.0.1', 80, timeout=4)
        connection.request('GET', '/.well-known/acme-challenge/' + token, headers={'Host': site.domain})
        response = connection.getresponse()
        need(response.status == 200 and response.read(100) == b'qa-ready\n', 'desafio HTTP local falhou')
        connection.close()
    finally:
        probe.unlink()
    print('OK desafio HTTP local e Nginx verificados.', flush=True)


def rollback(site):
    need(os.geteuid() == 0, 'requer root')
    config, enabled, backup = paths(site)
    record = manifest(backup)
    need(record['slug'] == site.slug and record['domain'] == site.domain, 'site divergente')
    need(sha(regular(config, mode=0o644)) == record['config_sha256'], 'configuração alterada')
    need(enabled.is_symlink() and os.readlink(enabled) == str(config), 'vínculo Nginx divergente')
    need(not os.path.lexists(DEFAULT), 'site padrão mudou')
    run('/usr/bin/systemctl', 'disable', '--now', 'nginx.service')
    enabled.unlink()
    config.unlink()
    if record['default'] == 'symlink':
        os.symlink(record['target'], DEFAULT)
    run('/usr/sbin/nginx', '-t')
    print('RESULTADO: desafio HTTP-01 desativado; backup e webroot preservados.', flush=True)


def main():
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('install', 'verify', 'rollback'))
    parser.add_argument('slug')
    parser.add_argument('domain')
    parser.add_argument('--expected-ip', required=True)
    args = parser.parse_args()
    site = SiteSpec(args.slug, args.domain)
    if args.action == 'install':
        install(site, args.expected_ip)
    elif args.action == 'verify':
        verify(site)
    else:
        rollback(site)


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit('FALHA: ' + str(error))
