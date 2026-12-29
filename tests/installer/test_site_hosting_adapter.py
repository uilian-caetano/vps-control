"""Test the privileged adapter's read/write boundary on disposable files."""
from pathlib import Path
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"installer/debian"))
if os.name == "posix":
    import activate_hosting_site as adapter


@unittest.skipUnless(os.name == "posix", "adaptador Debian POSIX")
class AdapterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.db = self.base / "panel.sqlite3"
        with sqlite3.connect(self.db) as db:
            db.execute("PRAGMA application_id=0x56505343")
            db.execute("PRAGMA user_version=5")
            db.execute("CREATE TABLE sites(id INTEGER PRIMARY KEY, slug TEXT, primary_domain TEXT, local_only INTEGER, state TEXT)")
            db.execute("CREATE TABLE site_domains(site_id INTEGER, domain TEXT)")
            db.execute("INSERT INTO sites VALUES (1,'alpha','alpha.example.com',0,'reserved')")
            db.executemany("INSERT INTO site_domains VALUES (1,?)", [('alpha.example.com',),('www.alpha.example.com',)])
        self.names=["alpha.example.com","www.alpha.example.com"]

    def test_snapshot_and_transactional_transition(self):
        with sqlite3.connect(self.db) as db:
            site, names, occupied, state=adapter.snapshot(db,"alpha")
            self.assertEqual((site.domain,names,occupied,state),(self.names[0],self.names,set(),"reserved"))
        with mock.patch.object(adapter.inventory,"DATABASE",self.db), \
             mock.patch.object(adapter.inventory,"safe_database"), \
             mock.patch.object(adapter.os,"geteuid",return_value=986), \
             mock.patch.object(adapter.pwd,"getpwnam") as account:
            account.return_value.pw_uid=986
            with self.assertRaisesRegex(RuntimeError,"inventario alterado"):
                adapter.transition("alpha",self.names[0],json.dumps(self.names[:1]),"activate")
            adapter.transition("alpha",self.names[0],json.dumps(self.names),"activate")
            adapter.transition("alpha",self.names[0],json.dumps(self.names),"restore")
            adapter.transition("alpha",self.names[0],json.dumps(self.names),"restore")
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT state FROM sites").fetchone(),("reserved",))

    def test_probe_creation_and_verified_cleanup(self):
        target=self.base/"probe.php"
        command=[sys.executable,"-I","-B","-c",adapter._PROBE_SCRIPT,str(target),"123abc"]
        subprocess.run([*command,"create"],check=True,capture_output=True)
        self.assertIn("123abc",target.read_text())
        with self.assertRaises(subprocess.CalledProcessError):
            subprocess.run([*command,"create"],check=True,capture_output=True)
        target.write_text("changed")
        with self.assertRaises(subprocess.CalledProcessError):
            subprocess.run([*command,"remove"],check=True,capture_output=True)
        self.assertEqual(target.read_text(),"changed")
        target.unlink()
        subprocess.run([*command,"create"],check=True,capture_output=True)
        subprocess.run([*command,"remove"],check=True,capture_output=True)
        self.assertFalse(target.exists())

if __name__=="__main__":
    unittest.main()
