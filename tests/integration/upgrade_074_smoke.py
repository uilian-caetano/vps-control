"""Rehearse code/unit upgrade from the exact 000074 source (disposable CI).

Service callbacks are simulated here; real PHP/Nginx are tested separately.
"""
import hashlib
import importlib.util
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import Mock
import shutil

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"installer/debian"))
import panel_release as release
import install_panel_dev as panel

def load_old_release(old):
    spec=importlib.util.spec_from_file_location("legacy_release",old/"installer/debian/panel_release.py")
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test(old, candidate):
    assert (old/"BUILD").read_text().strip()=="000074"
    assert (old/"composer.lock").read_bytes()==(candidate/"composer.lock").read_bytes()
    assert (old/"vendor/autoload.php").is_file()
    with tempfile.TemporaryDirectory(prefix="vps-upgrade-074-") as d:
        root=Path(d)
        app=root/"panel"; app.mkdir()
        config=root/"config"; config.mkdir()
        unit_dir=root/"units"; unit_dir.mkdir()
        data=root/"data"; data.mkdir()
        legacy=load_old_release(old)
        legacy.stage(old,app)
        original=release.tree(app)
        added_names=(*panel.HOSTING_UNITS,*panel.FIREWALL_STATUS_UNITS,*panel.SITE_BACKUP_UNITS,*panel.SITE_LOG_UNITS)
        old_names=tuple(n for n in panel.UNITS if n not in added_names)
        for name in old_names:
            template=old/"installer/templates"/name
            unit=unit_dir/name
            if template.exists():
                shutil.copyfile(template,unit)
            else:
                unit.write_text("synthetic generated unit "+name)
        manifest=config/"release.json"
        release.publish_manifest(manifest,release.record(app,[unit_dir/n for n in old_names]))
        db=data/"panel.sqlite3"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE synthetic_sessions (id TEXT PRIMARY KEY,value TEXT)")
            con.execute("INSERT INTO synthetic_sessions VALUES ('test-session','keep-me')")
        mfa=config/"mfa.key"; mfa.write_bytes(b"synthetic-mfa-fixture-only")
        def state():
            return {p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (db,mfa)}
        before=state()
        fake=Mock(APP=app,CONFIG=config,UNIT_DIR=unit_dir,SOURCE=candidate,UNITS=old_names,
                  HOSTING_UNITS=panel.HOSTING_UNITS,FIREWALL_STATUS_UNITS=panel.FIREWALL_STATUS_UNITS,SITE_BACKUP_UNITS=panel.SITE_BACKUP_UNITS,SITE_LOG_UNITS=panel.SITE_LOG_UNITS,MONITORS=panel.MONITORS)
        fake.listeners.return_value=[]
        fake.systemctl.return_value=Mock(stdout="not-found\n")
        backup=release.transition("update",fake)
        assert release.build(app)==release.build(candidate)
        assert all((unit_dir/n).is_file() for n in added_names)
        assert release.tree(backup/"app")==original and state()==before
        release.transition("rollback",fake)
        assert release.tree(app)==original and fake.UNITS==old_names
        assert all(not (unit_dir/n).exists() for n in added_names)
        assert state()==before
        # Rehearse failed health in the upgrade itself, not just the explicit rollback.
        fake.activate.side_effect=[RuntimeError("simulated health failure"),None]
        try:
            release.transition("update",fake)
        except RuntimeError as error:
            assert "simulated health failure" in str(error)
        else:
            raise AssertionError("failed health accepted")
        assert release.tree(app)==original and state()==before
        assert fake.UNITS==old_names and all(not (unit_dir/n).exists() for n in added_names)
    print("OK exact 000074 application tree -> candidate, rollback and failed-health recovery; synthetic data unchanged (service callbacks simulated).")

if __name__=="__main__":
    test(Path(sys.argv[1]),Path(sys.argv[2]))
