"""Activate the reserved fase4a.test DEV site on loopback, with guarded rollback."""

import argparse
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import pwd
import socket
import sqlite3
import stat
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bind_site_inventory as bridge
import prepare_site_dev as prepare
from provision_site_account import manifest_path, read_manifest, state_lock, verify

SITE = prepare.SITE
BACKUP = Path('/var/backups/vps-control-site-runtime-000034')
NGINX_AVAILABLE = Path('/etc/nginx/sites-available/vps-site-fase4a.conf')
NGINX_ENABLED = Path('/etc/nginx/sites-enabled/vps-site-fase4a.conf')
POOL = Path('/etc/php/8.4/fpm/pool.d/vps-site-fase4a.conf')
INDEX = Path(SITE.root) / 'index.php'
INDEX_DATA = b"<?php declare(strict_types=1); header('Content-Type: text/plain'); echo 'site ready';\n"
UNITS = ('php8.4-fpm.service', 'nginx.service')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def state():
    with closing(bridge.connect(bridge.DATABASE, True)) as db:
        row = db.execute('SELECT state,local_only,primary_domain FROM sites WHERE slug=?', (SITE.slug,)).fetchone()
        require(row is not None and row[1:] == (1, SITE.domain), 'registro de site divergente')
        return row[0]


def run(*command):
    subprocess.run(command, check=True, timeout=25)


def systemctl(action, unit):
    run('/usr/bin/systemctl', action, unit)


def services():
    for unit in UNITS + ('vps-control-panel-web.service', 'vps-control-panel-fpm.service'):
        systemctl('is-active', unit)


def account():
    fd = state_lock()
    try:
        verify(SITE, read_manifest(manifest_path(SITE.slug)))
    finally:
        os.close(fd)


def no_collision(*, reactivate=False):
    for path in (NGINX_AVAILABLE, NGINX_ENABLED, POOL):
        require(not os.path.lexists(path), f'destino ocupado: {path}')
    if reactivate:
        checked_file(INDEX, metadata()['index_sha256'])
    else:
        require(not os.path.lexists(INDEX), f'destino ocupado: {INDEX}')
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 8080))


def metadata():
    return {
        'slug': SITE.slug,
        'domain': SITE.domain,
        'nginx_sha256': sha(SITE.nginx_http().encode()),
        'pool_sha256': sha(SITE.fpm_pool().encode()),
        'index_sha256': sha(INDEX_DATA),
    }


def create_backup():
    require(not os.path.lexists(BACKUP), 'backup do runtime já existe')
    BACKUP.mkdir(mode=0o700)
    BACKUP.chmod(0o700)
    path = BACKUP / 'manifest.json'
    path.write_text(json.dumps(metadata(), sort_keys=True), encoding='utf-8')
    path.chmod(0o600)


def verify_backup():
    info = BACKUP.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
            'backup inseguro')
    path = BACKUP / 'manifest.json'
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600 and
            json.loads(path.read_text(encoding='utf-8')) == metadata(), 'manifesto divergente')


def write_new(path, data, mode, owner=0, group=0):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.fchown(fd, owner, group)
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb', closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(fd)


def checked_file(path, digest):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and sha(path.read_bytes()) == digest,
            f'arquivo de site alterado: {path}')


def check_symlink():
    require(NGINX_ENABLED.is_symlink() and os.readlink(NGINX_ENABLED) == str(NGINX_AVAILABLE),
            'vínculo Nginx alterado')


def syntax():
    run('/usr/sbin/php-fpm8.4', '-t')
    run('/usr/sbin/nginx', '-t')


def probe():
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        try:
            connection = http.client.HTTPConnection('127.0.0.1', 8080, timeout=2)
            try:
                connection.request('GET', '/index.php', headers={'Host': SITE.domain})
                response = connection.getresponse()
                body = response.read(100)
                if response.status == 200 and body == b'site ready':
                    return
            finally:
                connection.close()
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(0.25)
    raise RuntimeError('site não respondeu HTTP 200 esperado')


def transition(action):
    run('/usr/sbin/runuser', '-u', bridge.PANEL, '--', '/usr/bin/python3', '-I', '-B',
        str(Path(prepare.__file__).resolve()), action)


def remove_runtime(index=False):
    check_symlink()
    checked_file(NGINX_AVAILABLE, metadata()['nginx_sha256'])
    checked_file(POOL, metadata()['pool_sha256'])
    if index:
        checked_file(INDEX, metadata()['index_sha256'])
    NGINX_ENABLED.unlink()
    NGINX_AVAILABLE.unlink()
    POOL.unlink()
    if index:
        INDEX.unlink()


def install(reactivate=False):
    require(os.geteuid() == 0, 'requer root')
    bridge.safe_database(bridge.DATABASE)
    require(state() == 'reserved', 'site deve estar reservado no inventário')
    account()
    services()
    no_collision(reactivate=reactivate)
    if reactivate:
        verify_backup()
    else:
        create_backup()
    owner = pwd.getpwnam(SITE.user)
    web = pwd.getpwnam('www-data')
    created = []
    try:
        if not reactivate:
            write_new(INDEX, INDEX_DATA, 0o640, owner.pw_uid, web.pw_gid)
            created.append(INDEX)
        write_new(POOL, SITE.fpm_pool().encode(), 0o644)
        created.append(POOL)
        write_new(NGINX_AVAILABLE, SITE.nginx_http().encode(), 0o644)
        created.append(NGINX_AVAILABLE)
        os.symlink(str(NGINX_AVAILABLE), NGINX_ENABLED)
        created.append(NGINX_ENABLED)
        syntax()
        systemctl('reload', 'php8.4-fpm.service')
        systemctl('reload', 'nginx.service')
        probe()
        services()
        transition('activate')
        require(state() == 'active', 'estado ativo não persistiu')
    except BaseException:
        for path in reversed(created):
            if path == NGINX_ENABLED:
                check_symlink()
                path.unlink()
            elif path == NGINX_AVAILABLE:
                checked_file(path, metadata()['nginx_sha256'])
                path.unlink()
            elif path == POOL:
                checked_file(path, metadata()['pool_sha256'])
                path.unlink()
            elif path == INDEX and path.is_file() and sha(path.read_bytes()) == metadata()['index_sha256']:
                path.unlink()
        for unit in UNITS:
            systemctl('reload', unit)
        if state() == 'active':
            transition('deactivate')
        raise
    print('RESULTADO: site DEV HTTP em loopback ativo; inventário e serviços verificados.')


def rollback():
    require(os.geteuid() == 0, 'requer root')
    verify_backup()
    require(state() == 'active', 'site não está ativo')
    account()
    services()
    check_symlink()
    checked_file(NGINX_AVAILABLE, metadata()['nginx_sha256'])
    checked_file(POOL, metadata()['pool_sha256'])
    NGINX_ENABLED.unlink()
    NGINX_AVAILABLE.unlink()
    POOL.unlink()
    try:
        syntax()
        systemctl('reload', 'nginx.service')
        systemctl('reload', 'php8.4-fpm.service')
        transition('deactivate')
        require(state() == 'reserved', 'estado reservado não persistiu')
    except BaseException:
        write_new(POOL, SITE.fpm_pool().encode(), 0o644)
        write_new(NGINX_AVAILABLE, SITE.nginx_http().encode(), 0o644)
        os.symlink(str(NGINX_AVAILABLE), NGINX_ENABLED)
        for unit in UNITS:
            systemctl('reload', unit)
        if state() == 'reserved':
            transition('activate')
        raise
    print('RESULTADO: runtime DEV removido; inventário reservado e conteúdo do site preservados.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('install', 'rollback', 'reactivate'))
    action = parser.parse_args().action
    if action in ('install', 'reactivate'):
        install(reactivate=action == 'reactivate')
    else:
        rollback()


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(f'FALHA: {error}')
