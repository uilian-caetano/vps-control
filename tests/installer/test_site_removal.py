from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_removal import inventory_delete,require_idle_uid,publication_removable,resumable_checkpoint,fresh_removal_boundary,restartable_checkpoint,restored_http_boundary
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

    def test_preflight_retry_requires_no_checkpoint_or_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);root.chmod(0o700)
            (root/'other.json').touch()
            self.assertTrue(fresh_removal_boundary(root,'sample'))
            (root/'sample.json').touch()
            with self.assertRaises(RuntimeError):fresh_removal_boundary(root,'sample')
            (root/'sample.json').unlink()
            (root/'sample.4a1be4bf-8a33-4511-82fa-e9b6ce567193').mkdir()
            with self.assertRaises(RuntimeError):fresh_removal_boundary(root,'sample')

    def test_restored_retry_requires_no_mutation_and_exact_rollback(self):
        import json,hashlib
        target=snapshot(self.db,"sample")[0]
        old_job="4a1be4bf-8a33-4511-82fa-e9b6ce567193";new_job="4a1be4bf-8a33-4511-82fa-e9b6ce567194"
        value={"slug":target.site.slug,"domain":target.site.domain,"fingerprint":target.fingerprint,"job":old_job,
               "status":"review","quarantine":None,"runtime":"none","renewal":"none","dns":"preserved"}
        self.assertEqual(restartable_checkpoint(value,target,new_job),old_job)
        with self.assertRaises(RuntimeError):restartable_checkpoint({**value,"dns":"removed"},target,new_job)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);root.chmod(0o700);backup=root/'backup'
            nginx=root/'nginx';fpm=root/'fpm';link=root/'enabled'
            runtime={"slug":"sample","files":{nginx:b'nginx',fpm:b'fpm'},"nginx":nginx,"link":link}
            self.assertTrue(restored_http_boundary(runtime,backup,value))
            backup.mkdir(mode=0o700);http=backup/'http';http.mkdir(mode=0o700)
            for name,body in (('nginx.conf',b'nginx'),('fpm.conf',b'fpm')):
                p=http/name;p.write_bytes(body);p.chmod(0o600)
            marker=http/'deactivation.json'
            record={"slug":"sample","status":"rolled_back","link":str(link),"files":{str(path):hashlib.sha256(body).hexdigest() for path,body in runtime['files'].items()}}
            marker.write_text(json.dumps(record));marker.chmod(0o600)
            self.assertTrue(restored_http_boundary(runtime,backup,value))
            marker.write_text(json.dumps({**record,"status":"review"}))
            with self.assertRaises(RuntimeError):restored_http_boundary(runtime,backup,value)
