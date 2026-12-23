"""Guarded DEV inventory upgrade for an existing Debian 13 panel."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2]
APP = Path('/opt/vps-control-panel')
DATABASE = Path('/var/lib/vps-control-panel/panel.sqlite3')
BACKUP = Path('/var/backups/vps-control-sites-inventory-000025')
PANEL = 'vps-control-panel'
OLD = {
    'src/app/PanelDatabase.php': '6d777b3c03b02a25fd6ee5b1b94758fd1d6ef6a6f2998e653eb2b2a0bff93437',
    'src/app/Authentication.php': 'a1ce8488d2f19401afefb318372b5c9e4f098cca598b32af3240b665fa4f3315',
    'src/bin/auth-security.php': '6f5059422e87ca19d336f29ac1867572d9453de8b7e8b801200946c051b76734',
    'src/routes/auth.php': '43bef2fa3d40af2fac88e08b791b25097cfc38bf097240efed4f6f1c1e1030af',
    'src/resources/admin.php': '229a509b5cb1c3e55a53ad304fc1812babf9d33c04479665f8ffc137e707564d',
}
NEW = (
    'src/app/SiteInventory.php',
    'src/bin/sites-inventory.php',
    'database/migrations/005_sites_inventory.sql',
    'installer/debian/manage_inventory_dev.py',
)
ALL = tuple(OLD) + NEW


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_file(path, owner=0):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == owner and not info.st_mode & 0o022,
            f'arquivo inseguro: {path}')
    return info


def safe_dir(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
            f'diretório de backup inseguro: {path}')


def fresh(path):
    return not os.path.lexists(path)


def db_version():
    owner = pwd.getpwnam(PANEL).pw_uid
    info = safe_file(DATABASE, owner)
    require(stat.S_IMODE(info.st_mode) == 0o600, 'modo do SQLite divergente')
    db = sqlite3.connect('file:' + str(DATABASE) + '?mode=ro', uri=True, timeout=5)
    try:
        require(db.execute('PRAGMA application_id').fetchone()[0] == 0x56505343, 'SQLite não pertence ao painel')
        require(db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'SQLite sem integridade')
        return db.execute('PRAGMA user_version').fetchone()[0]
    finally:
        db.close()


def systemctl(*args):
    subprocess.run(['/usr/bin/systemctl', *args], check=True, timeout=30)


def verify_panel():
    for unit in ('vps-control-panel-fpm.service', 'vps-control-panel-web.service', 'vps-control-audit-prune.timer'):
        systemctl('is-active', '--quiet', unit)
    subprocess.run(['/usr/bin/python3', '-I', '-B', APP / 'installer/debian/install_panel_dev.py', 'verify'],
                   check=True, timeout=45)


def restart_fpm():
    systemctl('restart', 'vps-control-panel-fpm.service')
    socket = Path('/run/vps-control-panel-fpm/panel.sock')
    for _ in range(30):
        if socket.is_socket():
            return
        time.sleep(0.2)
    raise RuntimeError('socket PHP-FPM indisponível após restart')


def copy_atomically(path, data, mode):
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


def backup_db():
    source = sqlite3.connect('file:' + str(DATABASE) + '?mode=ro', uri=True, timeout=5)
    target = BACKUP / 'panel.sqlite3'
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    saved = sqlite3.connect(str(target), timeout=5)
    try:
        source.backup(saved)
        require(saved.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'backup SQLite inválido')
        require(saved.execute('PRAGMA user_version').fetchone()[0] == 4, 'versão do backup divergente')
    finally:
        saved.close()
        source.close()
    target.chmod(0o600)
    return sha(target.read_bytes())


def install(reuse=False):
    require(db_version() == 4, 'SQLite deve estar no esquema 4')
    verify_panel()
    if reuse:
        safe_dir(BACKUP)
    else:
        require(fresh(BACKUP), 'backup já existe; use reactivate após rollback verificado')
    source_bytes = {name: (SOURCE / name).read_bytes() for name in ALL}
    for name, expected in OLD.items():
        path = APP / name
        safe_file(path)
        require(sha(path.read_bytes()) == expected, f'arquivo instalado diverge: {name}')
    for name in NEW:
        require(fresh(APP / name), f'destino ocupado: {name}')
    for name in ALL:
        if name.endswith('.php'):
            subprocess.run(['/usr/bin/php8.4', '-l', SOURCE / name], check=True, timeout=10,
                           stdout=subprocess.DEVNULL)
    new_hashes = {name: sha(data) for name, data in source_bytes.items()}
    if reuse:
        safe_file(BACKUP / 'manifest.json')
        manifest = json.loads((BACKUP / 'manifest.json').read_text(encoding='utf-8'))
        require(manifest['old'] == OLD and set(manifest['new']) == set(ALL) and
                all(isinstance(value, str) and len(value) == 64 for value in manifest['new'].values()),
                'backup de revisão incompatível')
        saved = BACKUP / 'panel.sqlite3'
        safe_file(saved)
        require(sha(saved.read_bytes()) == manifest['database_backup'], 'backup SQLite alterado')
        for name, expected in OLD.items():
            path = BACKUP / Path(name).name
            safe_file(path)
            require(sha(path.read_bytes()) == expected, 'backup de código alterado')
        if manifest['new'] != new_hashes:
            manifest['new'] = new_hashes
            copy_atomically(BACKUP / 'manifest.json', json.dumps(manifest, sort_keys=True).encode(), 0o600)
    else:
        BACKUP.mkdir(mode=0o700)
        BACKUP.chmod(0o700)
        for name in OLD:
            path = BACKUP / Path(name).name
            require(fresh(path), 'colisão no backup')
            path.write_bytes((APP / name).read_bytes())
            path.chmod(0o600)
            require(sha(path.read_bytes()) == OLD[name], 'backup divergente')
        db_hash = backup_db()
        manifest = {'old': OLD, 'new': new_hashes, 'database_backup': db_hash}
        meta = BACKUP / 'manifest.json'
        meta.write_text(json.dumps(manifest, sort_keys=True), encoding='utf-8')
        meta.chmod(0o600)
    print('OK backup privado e íntegro em', BACKUP, flush=True)
    for name, data in source_bytes.items():
        path = APP / name
        if name in OLD:
            copy_atomically(path, data, stat.S_IMODE(path.stat().st_mode))
        else:
            with path.open('xb') as output:
                output.write(data)
            path.chmod(0o644)
        require(sha(path.read_bytes()) == manifest['new'][name], f'cópia divergente: {name}')
    subprocess.run(['/usr/sbin/runuser', '-u', PANEL, '--', '/usr/bin/php8.4',
                    APP / 'src/bin/sites-inventory.php', 'migrate', DATABASE], check=True, timeout=45)
    require(db_version() == 5, 'migração não aplicada')
    restart_fpm()
    verify_panel()
    print('RESULTADO: inventário instalado; SQLite no esquema 5; serviços ativos.', flush=True)


def rollback():
    version = db_version()
    require(version in (4, 5), 'SQLite deve estar no esquema 4 ou 5')
    safe_dir(BACKUP)
    safe_file(BACKUP / 'manifest.json')
    manifest = json.loads((BACKUP / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest['old'] == OLD and set(manifest['new']) == set(ALL), 'manifesto divergente')
    saved = BACKUP / 'panel.sqlite3'
    safe_file(saved)
    require(sha(saved.read_bytes()) == manifest['database_backup'], 'backup SQLite alterado')
    for name in ALL:
        path = APP / name
        if name in NEW and fresh(path):
            continue
        safe_file(path)
        acceptable = {manifest['new'][name]}
        if name in OLD:
            acceptable.add(OLD[name])
        require(sha(path.read_bytes()) in acceptable, f'arquivo atual alterado: {name}')
    for name, expected in OLD.items():
        path = BACKUP / Path(name).name
        safe_file(path)
        require(sha(path.read_bytes()) == expected, 'backup de código alterado')
    if version == 5:
        readonly = sqlite3.connect('file:' + str(DATABASE) + '?mode=ro', uri=True, timeout=5)
        try:
            require(readonly.execute('SELECT COUNT(*) FROM sites').fetchone()[0] == 0 and
                    readonly.execute('SELECT COUNT(*) FROM site_domains').fetchone()[0] == 0,
                    'cadastros existentes impedem rollback')
        finally:
            readonly.close()
        script = (
            "import sqlite3,sys; db=sqlite3.connect(sys.argv[1],timeout=5); "
            "db.execute('BEGIN IMMEDIATE'); "
            "count=db.execute('SELECT COUNT(*) FROM sites').fetchone()[0]; "
            "domains=db.execute('SELECT COUNT(*) FROM site_domains').fetchone()[0]; "
            "assert count==0 and domains==0,'cadastros existentes impedem rollback'; "
            "db.execute('DROP TABLE site_domains'); db.execute('DROP TABLE sites'); "
            "db.execute('PRAGMA user_version = 4'); db.commit()"
        )
        subprocess.run(['/usr/sbin/runuser', '-u', PANEL, '--', '/usr/bin/python3', '-I', '-B', '-c', script,
                        str(DATABASE)], check=True, timeout=30)
    for name in OLD:
        path = APP / name
        copy_atomically(path, (BACKUP / Path(name).name).read_bytes(), stat.S_IMODE(path.stat().st_mode))
    for name in NEW:
        (APP / name).unlink(missing_ok=True)
    require(db_version() == 4, 'rollback de esquema falhou')
    restart_fpm()
    verify_panel()
    print('RESULTADO: esquema 4 e código anterior restaurados; sessões e auditoria preservadas.', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('install', 'rollback', 'reactivate'))
    action = parser.parse_args().action
    require(os.geteuid() == 0, 'requer root')
    with open('/run/lock/vps-control-inventory.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action in ('install', 'reactivate'):
            try:
                install(reuse=action == 'reactivate')
            except BaseException:
                if (BACKUP / 'manifest.json').is_file():
                    rollback()
                raise
        else:
            rollback()


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, sqlite3.Error, subprocess.SubprocessError, ValueError) as error:
        print('FALHA:', error, file=sys.stderr)
        sys.exit(1)
