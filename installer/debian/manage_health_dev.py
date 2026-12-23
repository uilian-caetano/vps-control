"""Install or revert the local health monitor on the Debian DEV panel."""
import hashlib
import os
from pathlib import Path
import pwd
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
APP = Path('/opt/vps-control-panel')
UNIT = Path('/etc/systemd/system')
BACKUP = Path('/var/backups/vps-control-health-000018')
PANEL = APP / 'src/resources/dashboard.php'
OLD = '7c6d8b15792ed326d014ae7c54abd7b8a900f0f4fc4040fa9373c7108814f73f'
NEW_FILES = ('agent/src/local_health.py', 'database/health_v1.sql',
             'src/app/LocalHealth.php', 'src/resources/health.php')
NAMES = ('vps-control-health.service', 'vps-control-health.timer')


def run(*args):
    return subprocess.check_output(args, text=True, timeout=40).strip()


def timer_disabled():
    state = subprocess.run(['/usr/bin/systemctl', 'is-enabled', NAMES[1]],
                           capture_output=True, text=True, timeout=10)
    return state.stdout.strip() == 'disabled' and state.returncode in (0, 1)


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def owned(path):
    info = path.lstat()
    check(not path.is_symlink() and info.st_uid == 0 and not info.st_mode & 0o022,
          f'Caminho inseguro: {path}')
    if not path.is_dir():
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f'Arquivo inesperado: {path}')


def digest(path):
    owned(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    run('/usr/bin/python3', '-I', '-B', APP/'installer/debian/install_panel_dev.py', 'verify')
    check(run('/usr/bin/systemctl', 'is-active', 'vps-control-metrics.timer') == 'active',
          'Timer de métricas indisponível')


def replace(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        candidate = Path(temporary.name)
        temporary.write(content)
    try:
        candidate.chmod(stat.S_IMODE(path.stat().st_mode))
        if path.suffix == '.php':
            run('/usr/bin/php8.4', '-n', '-l', candidate)
        os.replace(candidate, path)
    finally:
        candidate.unlink(missing_ok=True)


def main(action):
    check(os.geteuid() == 0 and action in ('install', 'rollback', 'reactivate'),
          'Uso: install | rollback | reactivate')
    for path in (APP, APP/'agent', APP/'agent/src', APP/'database', APP/'src',
                 APP/'src/app', APP/'src/resources', UNIT, BACKUP.parent, PANEL):
        owned(path)
    verify()
    current = (ROOT/'src/resources/dashboard.php').read_bytes()
    content = {APP/name: (ROOT/name).read_bytes() for name in NEW_FILES}
    content.update({UNIT/name: (ROOT/'installer/templates'/name).read_bytes() for name in NAMES})
    if action == 'rollback':
        owned(BACKUP)
        saved = BACKUP/'dashboard.php'
        check(digest(saved) == OLD and PANEL.read_bytes() == current, 'Versão alterada')
        for path, expected in content.items():
            check(digest(path) == hashlib.sha256(expected).hexdigest(), f'Arquivo alterado: {path}')
        run('/usr/bin/systemctl', 'disable', '--now', NAMES[1])
        run('/usr/bin/systemctl', 'stop', NAMES[0])
        replace(PANEL, saved.read_bytes())
        verify()
        print('RESULTADO: painel anterior restaurado e timer de saúde desativado. Histórico preservado.')
        return

    if action == 'reactivate':
        owned(BACKUP)
        check(digest(BACKUP/'dashboard.php') == OLD and digest(PANEL) == OLD,
              'Backup ou painel anterior divergente')
        for path, expected in content.items():
            check(digest(path) == hashlib.sha256(expected).hexdigest(), f'Arquivo alterado: {path}')
        check(timer_disabled(), 'Timer não está desabilitado')
        run('/usr/bin/systemctl', 'enable', '--now', NAMES[1])
        try:
            deadline = time.monotonic() + 90
            database = Path('/var/lib/vps-control-health/health.sqlite3')
            baseline = database.stat().st_mtime_ns if database.exists() else 0
            while time.monotonic() < deadline:
                if database.is_file() and database.stat().st_mtime_ns > baseline:
                    with sqlite3.connect(f'file:{database}?mode=ro', uri=True) as db:
                        row = db.execute('SELECT outcome,expires FROM checks WHERE target=? ORDER BY minute DESC LIMIT 1', ('https',)).fetchone()
                    if row and row[0] == 'ok' and row[1] > time.time():
                        break
                time.sleep(3)
            else:
                raise RuntimeError('Nova verificação HTTPS não foi confirmada')
            replace(PANEL, current)
            verify()
        except BaseException:
            subprocess.run(['/usr/bin/systemctl', 'disable', '--now', NAMES[1]], check=False)
            if hashlib.sha256(PANEL.read_bytes()).digest() == hashlib.sha256(current).digest():
                replace(PANEL, (BACKUP/'dashboard.php').read_bytes())
            raise
        print('RESULTADO: monitor reativado, dashboard restaurado e histórico preservado.')
        return

    check(digest(PANEL) == OLD, 'Versão do dashboard diferente da esperada')
    check(not BACKUP.exists(), 'Backup já existente')
    for path in content:
        check(not os.path.lexists(path), f'Destino existente: {path}')
    for name in NAMES:
        check(run('/usr/bin/systemctl', 'show', name, '-p', 'LoadState', '--value') == 'not-found',
              f'Unidade existente: {name}')
    expected = hashlib.sha256(current).hexdigest()
    BACKUP.mkdir(mode=0o700)
    (BACKUP/'dashboard.php').write_bytes(PANEL.read_bytes())
    check(digest(BACKUP/'dashboard.php') == OLD, 'Backup inválido')
    print('OK backup do dashboard e pré-condições.', flush=True)
    try:
        for path, data in content.items():
            with path.open('xb') as output:
                output.write(data)
            path.chmod(0o644)
        for path in content:
            if path.suffix == '.php':
                run('/usr/bin/php8.4', '-n', '-l', path)
        run('/usr/bin/systemd-analyze', 'verify', *(UNIT/name for name in NAMES))
        run('/usr/bin/systemctl', 'daemon-reload')
        run('/usr/bin/systemctl', 'enable', '--now', NAMES[1])
        deadline = time.monotonic() + 90
        database = Path('/var/lib/vps-control-health/health.sqlite3')
        while time.monotonic() < deadline:
            if database.is_file():
                with sqlite3.connect(f'file:{database}?mode=ro', uri=True) as db:
                    row = db.execute('SELECT outcome,expires FROM checks WHERE target=? ORDER BY minute DESC LIMIT 1', ('https',)).fetchone()
                if row and row[0] == 'ok' and row[1] > time.time():
                    break
            time.sleep(3)
        else:
            raise RuntimeError('Sonda HTTPS não confirmou resultado válido')
        check(run('/usr/bin/systemctl', 'is-enabled', NAMES[1]) == 'enabled', 'Timer desabilitado')
        check(digest(PANEL) == OLD, 'Dashboard alterado durante a instalação')
        replace(PANEL, current)
        time.sleep(2)
        verify()
        check(digest(PANEL) == expected, 'Dashboard não foi atualizado')
    except BaseException:
        subprocess.run(['/usr/bin/systemctl', 'disable', '--now', NAMES[1]], check=False)
        if PANEL.is_file() and hashlib.sha256(PANEL.read_bytes()).hexdigest() == expected:
            replace(PANEL, (BACKUP/'dashboard.php').read_bytes())
        raise
    print('RESULTADO: monitor local ativo, timer habilitado e dashboard atualizado.')


if __name__ == '__main__':
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else '')
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f'FALHA: {error}')
