"""Enable the already authenticated /sites route on the DEV loopback panel."""

import argparse
import fcntl
import hashlib
import http.client
import os
from pathlib import Path
import ssl
import stat
import subprocess
import sys
import tempfile
import time

SITE = Path('/etc/vps-control-panel/site.conf')
BACKUP = Path('/etc/vps-control-panel/site.conf.before-sites-000027')
CONFIG = Path('/etc/vps-control-panel/nginx.conf')
CA = Path('/etc/vps-control-panel/tls/ca.crt')
OLD = b'    location ~ ^/(healthz|login|mfa|admin|logout|sessions/revoke-others|recovery/codes)$ {'
NEW = b'    location ~ ^/(healthz|login|mfa|admin|logout|sessions/revoke-others|recovery/codes|sites)$ {'
EXPECTED_OLD = '35dc4e5c5095f1f4e6d6b517f1f80f6e92971eeb9b53e13130ca0385821fc8ec'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def patched(old):
    require(sha(old) == EXPECTED_OLD and old.count(OLD) == 1, 'configuração Nginx divergente')
    return old.replace(OLD, NEW, 1)


def checked(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1 and
            not info.st_mode & 0o022, f'arquivo inseguro: {path}')
    return info


def atomic(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        candidate = Path(output.name)
        output.write(data)
        output.flush()
        os.fsync(output.fileno())
    try:
        candidate.chmod(mode)
        os.replace(candidate, path)
    finally:
        candidate.unlink(missing_ok=True)


def syntax():
    subprocess.run(['/usr/sbin/runuser', '-u', 'www-data', '--', '/usr/sbin/nginx', '-t', '-e', 'stderr',
                    '-p', '/run/vps-control-panel-web/', '-c', str(CONFIG)], check=True, timeout=20)


def restart():
    subprocess.run(['/usr/bin/systemctl', 'restart', 'vps-control-panel-web.service'], check=True, timeout=30)
    subprocess.run(['/usr/bin/systemctl', 'is-active', '--quiet', 'vps-control-panel-fpm.service'], check=True, timeout=8)


def https(path, expected):
    context = ssl.create_default_context(cafile=str(CA))
    for attempt in range(15):
        try:
            client = http.client.HTTPSConnection('127.0.0.1', 18443, context=context, timeout=3)
            try:
                client.request('GET', path)
                status = client.getresponse().status
            finally:
                client.close()
            require(status == expected, f'HTTPS {path}: {status}, esperado {expected}')
            return
        except (OSError, TimeoutError):
            if attempt == 14:
                raise
            time.sleep(0.3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('install', 'rollback'))
    action = parser.parse_args().action
    require(os.geteuid() == 0, 'requer root')
    with open('/run/lock/vps-control-sites-route.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = SITE.read_bytes()
        checked(SITE)
        if action == 'install':
            require(not os.path.lexists(BACKUP), 'backup já existe')
            target = patched(current)
            with BACKUP.open('xb') as output:
                output.write(current)
            BACKUP.chmod(0o600)
            require(sha(BACKUP.read_bytes()) == EXPECTED_OLD, 'backup divergente')
        else:
            checked(BACKUP)
            saved = BACKUP.read_bytes()
            target = patched(saved)
            require(current == target, 'configuração atual divergente')
            target = saved
        mode = stat.S_IMODE(SITE.stat().st_mode)
        try:
            atomic(SITE, target, mode)
            syntax()
            restart()
            https('/healthz', 200)
            https('/login', 200)
            https('/sites', 303 if action == 'install' else 404)
        except BaseException:
            atomic(SITE, current, mode)
            syntax()
            restart()
            raise
        print('RESULTADO: rota /sites ' + ('ativa' if action == 'install' else 'revertida') +
              '; HTTPS local e serviços verificados.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ssl.SSLError) as error:
        print('FALHA:', error, file=sys.stderr)
        sys.exit(1)
