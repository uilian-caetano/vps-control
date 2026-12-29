from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_removal import inventory_delete,require_idle_uid,publication_removable,resumable_checkpoint
from site_publication_inventory import snapshot

class RemovalTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:");self.addCleanup(self.db.close)
        self.db.executescript("PRAGMA foreign_keys=ON; CREATE TABLE sites(id INTEGER PRIMARY KEY,created_at,primary_domain,local_only,state,slug); CREATE TABLE site_domains(site_id REFERENCES sites(id) ON DELETE CASCADE,domain); INSERT INTO sites VALUES(1,100,'sample.test',1,'reserved','sample'); INSERT INTO sites VALUES(2,101,'other.test',1,'reserved','other'); INSERT INTO site_domains VALUES(1,'sample.test'); INSERT INTO site_domains VALUES(1,'alias.test'); INSERT INTO site_domains VALUES(2,'other.test');")

    def test_delete_exact_target_and_aliases(self):
        target=snapshot(self.db,"sample")[0]
        with self.assertRaises(RuntimeError):inventory_delete(self.db,"sample","0"*64,"reserved")
        self.assertEqual(self.db.execute("SELECT count(*) FROM sites").fetchone()[0],2)
        inventory_delete(self.db,"sample",target.fingerprint,"reserved")
        self.assertEqual(self.db.execute("SELECT slug FROM sites").fetchall(),[("other",)])
        self.assertEqual(self.db.execute("SELECT domain FROM site_domains").fetchall(),[("other.test",)])

    def test_publication_gate(self):
        self.assertTrue(publication_removable(None,"active",False))
        self.assertTrue(publication_removable({"status":"done","stage":"complete"},"active",False))
        self.assertTrue(publication_removable({"status":"failed","stage":"http"},"reserved",False))
        for status in ("review","pending","running"):
            self.assertFalse(publication_removable({"status":status,"stage":"http"},"reserved",False))
        self.assertFalse(publication_removable({"status":"failed","stage":"dns"},"active",False))

    def test_uid_running_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);proc=root/"123";proc.mkdir();(proc/"status").write_text("Name: sample\nUid:\t12345\t12345\t12345\t12345\n")
            with self.assertRaises(RuntimeError):require_idle_uid(12345,proc=root)
            require_idle_uid(12346,proc=root)

    def test_resume_only_untouched_renewal_boundary(self):
        target=snapshot(self.db,"sample")[0]
        old_job="4a1be4bf-8a33-4511-82fa-e9b6ce567193";new_job="4a1be4bf-8a33-4511-82fa-e9b6ce567194"
        value={"slug":target.site.slug,"domain":target.site.domain,"fingerprint":target.fingerprint,"job":old_job,
               "status":"review","quarantine":None,"runtime":"disabled","renewal":"none","dns":"preserved"}
        self.assertEqual(resumable_checkpoint(value,target,new_job),old_job)
        for key,bad in [("status","done"),("renewal","disabled"),("dns","removed"),("runtime","none"),("domain","other.test"),("quarantine",{}),("job",new_job)]:
            with self.assertRaises(RuntimeError):resumable_checkpoint({**value,key:bad},target,new_job)
        with self.assertRaises(RuntimeError):resumable_checkpoint({**value,"resumed_from":old_job},target,new_job)
