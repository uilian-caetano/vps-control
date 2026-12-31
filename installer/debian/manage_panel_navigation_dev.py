"""Guarded DEV update for the existing panel navigation."""

import argparse
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import ssl
import stat
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2]
APP = Path('/opt/vps-control-panel')
BACKUP = Path('/var/backups/vps-control-navigation-000028')
FILES = {
    'src/routes/auth.php': 'c45008ea3143cdfd7dec0593a180ae452f23fec4a9f9b18c3cb7ea03db0e13d0',
    'src/resources/admin.php': 'd5bb52e790e2af4f7b0c93598847e9ca9fceffddf0e62337dd38f88fde51d3e3',
}

ADMIN_EDITS = (
    (
        b'header button{color:white;background:transparent;border-color:#526881}\n',
        b'header button{color:white;background:transparent;border-color:#526881}\n'
        b'.section-nav{background:transparent;padding:0;justify-content:flex-start;gap:6px}'
        b'.section-nav a{color:white;padding:8px 13px}'
        b'.section-nav a:hover,.section-nav a[aria-current]{background:#28618b}\n',
    ),
    (
        b'</b><div class="row account"><?= $name ?>',
        b'</b><?= panelNavigation(\'admin\') ?><div class="row account"><?= $name ?>',
    ),
    (
        b'<main><p><a href="/sites">Sites cadastrados</a></p><div class="row">',
        b'<main><div class="row">',
    ),
)


def update_admin(data):
    for old, new in ADMIN_EDITS:
        require(data.count(old) == 1, 'âncora do menu ausente ou repetida')
        data = data.replace(old, new, 1)
    return data


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_file(path):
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


def restart():
    subprocess.run(['/usr/bin/systemctl', 'restart', 'vps-control-panel-fpm.service'], check=True, timeout=30)
    socket = Path('/run/vps-control-panel-fpm/panel.sock')
    for _ in range(30):
        if socket.is_socket():
            return
        time.sleep(0.2)
    raise RuntimeError('socket PHP-FPM indisponível')


def https(path, expected):
    context = ssl.create_default_context(cafile='/etc/vps-control-panel/tls/ca.crt')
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


def verify():
    for path, expected in (('/healthz', 200), ('/login', 200), ('/admin', 303), ('/sites', 303)):
        https(path, expected)


def install():
    require(all(len(value) == 64 and all(char in '0123456789abcdef' for char in value)
                for value in FILES.values()), 'hash SHA-256 do instalador inválido')
    require(not os.path.lexists(BACKUP), 'backup já existe')
    current = {}
    updated = {}
    modes = {}
    for name, expected in FILES.items():
        path = APP / name
        modes[name] = stat.S_IMODE(safe_file(path).st_mode)
        current[name] = path.read_bytes()
        require(sha(current[name]) == expected, f'arquivo instalado divergente: {name}')
        updated[name] = update_admin(current[name]) if name == 'src/resources/admin.php' else (SOURCE / name).read_bytes()
        if name == 'src/resources/admin.php':
            with tempfile.NamedTemporaryFile(suffix='.php') as candidate:
                candidate.write(updated[name])
                candidate.flush()
                subprocess.run(['/usr/bin/php8.4', '-l', candidate.name], check=True, timeout=10,
                               stdout=subprocess.DEVNULL)
        else:
            subprocess.run(['/usr/bin/php8.4', '-l', SOURCE / name], check=True, timeout=10,
                           stdout=subprocess.DEVNULL)
    verify()
    BACKUP.mkdir(mode=0o700)
    BACKUP.chmod(0o700)
    for name, data in current.items():
        path = BACKUP / Path(name).name
        with path.open('xb') as output:
            output.write(data)
        path.chmod(0o600)
        require(sha(path.read_bytes()) == FILES[name], 'backup divergente')
    manifest = {'old': FILES, 'new': {name: sha(data) for name, data in updated.items()}}
    path = BACKUP / 'manifest.json'
    path.write_text(json.dumps(manifest, sort_keys=True), encoding='utf-8')
    path.chmod(0o600)
    try:
        for name, data in updated.items():
            atomic(APP / name, data, modes[name])
        restart()
        verify()
    except BaseException:
        for name, data in current.items():
            atomic(APP / name, data, modes[name])
        restart()
        verify()
        raise
    print('RESULTADO: menu do painel instalado; HTTPS e serviços preservados.', flush=True)


def rollback():
    info = BACKUP.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
            'backup inseguro')
    safe_file(BACKUP / 'manifest.json')
    manifest = json.loads((BACKUP / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest['old'] == FILES and set(manifest['new']) == set(FILES), 'manifesto divergente')
    for name in FILES:
        saved = BACKUP / Path(name).name
        current = APP / name
        safe_file(saved)
        safe_file(current)
        require(sha(saved.read_bytes()) == FILES[name] and
                sha(current.read_bytes()) == manifest['new'][name], f'arquivo alterado: {name}')
    for name in FILES:
        current = APP / name
        atomic(current, (BACKUP / Path(name).name).read_bytes(), stat.S_IMODE(current.stat().st_mode))
    restart()
    verify()
    print('RESULTADO: menu anterior restaurado; HTTPS e serviços preservados.', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('install', 'rollback'))
    action = parser.parse_args().action
    require(os.geteuid() == 0, 'requer root')
    with open('/run/lock/vps-control-navigation.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == 'install':
            install()
        else:
            rollback()


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ssl.SSLError, ValueError) as error:
        print('FALHA:', error, file=sys.stderr)
        sys.exit(1)
