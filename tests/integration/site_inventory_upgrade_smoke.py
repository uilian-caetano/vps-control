"""Exercise the guarded upgrade in a disposable Debian 13 CI container."""

import importlib.util
import os
from pathlib import Path
import pwd
import shutil
import sqlite3
import tempfile

assert os.geteuid() == 0 and os.environ.get('VPS_CONTROL_CI_DISPOSABLE') == '1'
root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('upgrade', root / 'installer/debian/manage_inventory_dev.py')
upgrade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upgrade)
panel = pwd.getpwnam('vps-control-panel')
with tempfile.TemporaryDirectory(prefix='vps-inventory-ci-') as temp:
    base = Path(temp)
    base.chmod(0o755)
    upgrade.APP = base / 'app'
    upgrade.BACKUP = base / 'backup'
    (upgrade.APP / 'database/migrations').mkdir(parents=True)
    (upgrade.APP / 'installer/debian').mkdir(parents=True)
    data = base / 'data'
    data.mkdir(mode=0o700)
    os.chown(data, panel.pw_uid, panel.pw_gid)
    upgrade.DATABASE = data / 'panel.sqlite3'
    connection = sqlite3.connect(str(upgrade.DATABASE))
    for number in range(1, 5):
        path = next((root / 'database/migrations').glob(f'{number:03d}_*.sql'))
        connection.executescript(path.read_text(encoding='utf-8'))
    connection.execute('PRAGMA application_id = 0x56505343')
    connection.execute('PRAGMA user_version = 4')
    connection.commit()
    connection.close()
    upgrade.DATABASE.chmod(0o600)
    os.chown(upgrade.DATABASE, panel.pw_uid, panel.pw_gid)
    old = {}
    for name in upgrade.OLD:
        path = upgrade.APP / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = b'<?php\n// installed prior version\n'
        path.write_bytes(data)
        path.chmod(0o644)
        old[name] = upgrade.sha(data)
    upgrade.OLD = old
    helper = upgrade.APP / 'src/bin/interactive-password.php'
    shutil.copyfile(root / 'src/bin/interactive-password.php', helper)
    upgrade.verify_panel = lambda: None
    upgrade.restart_fpm = lambda: None
    upgrade.install()
    assert upgrade.db_version() == 5
    connection = sqlite3.connect(str(upgrade.DATABASE))
    connection.execute("INSERT INTO administrators (username,password_hash,created_at) VALUES ('test','hash','now')")
    connection.execute("INSERT INTO sites (slug,primary_domain,php_version,local_only,state,created_by,created_at) VALUES ('testsite','testsite.test','8.4',1,'draft',1,1)")
    connection.commit()
    connection.close()
    try:
        upgrade.rollback()
        raise AssertionError('rollback accepted registered site')
    except RuntimeError as error:
        assert 'cadastros existentes' in str(error)
    connection = sqlite3.connect(str(upgrade.DATABASE))
    connection.execute('DELETE FROM sites')
    connection.commit()
    connection.close()
    upgrade.rollback()
    assert upgrade.db_version() == 4
    assert all(upgrade.sha((upgrade.APP / name).read_bytes()) == value for name, value in old.items())
    assert all(not (upgrade.APP / name).exists() for name in upgrade.NEW)
    connection = sqlite3.connect(str(upgrade.DATABASE))
    assert connection.execute('SELECT COUNT(*) FROM administrators').fetchone()[0] == 1
    connection.close()
    upgrade.install(reuse=True)
    assert upgrade.db_version() == 5
    upgrade.rollback()
    assert upgrade.db_version() == 4
print('OK instalação, backup, migração, proteção de dados e rollback no container descartável.')
