import sys,sqlite3,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_publication_inventory import snapshot
from activate_hosting_site import snapshot as php_snapshot

class RuntimeInventoryTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close)
        self.db.executescript("""PRAGMA user_version=5;
          CREATE TABLE sites(id INTEGER PRIMARY KEY,created_at INTEGER,primary_domain TEXT,local_only INTEGER,state TEXT,slug TEXT);
          CREATE TABLE site_domains(site_id INTEGER,domain TEXT);
          INSERT INTO sites VALUES(1,100,'sample.example.net',0,'reserved','sample');
          INSERT INTO site_domains VALUES(1,'sample.example.net');""")
    def test_legacy_fingerprint_and_python_identity(self):
        target,_,_=snapshot(self.db,'sample')
        self.assertEqual(target.runtime,'php')
        self.assertEqual(target.fingerprint,'0fde535504477067730485198515d85dca8c0fb35e52214f4a46cbdc0a58be12')
        self.db.execute("ALTER TABLE sites ADD COLUMN runtime TEXT NOT NULL DEFAULT 'php' CHECK(runtime IN ('php','python-wsgi','python-asgi'))")
        self.db.execute("PRAGMA user_version=6")
        self.assertEqual(snapshot(self.db,'sample')[0],target)
        self.db.execute("UPDATE sites SET runtime='python-wsgi' WHERE id=1")
        p=snapshot(self.db,'sample')[0]
        self.assertEqual(p.runtime,'python-wsgi')
        self.assertEqual(p.fingerprint,'94dc0d773c66d584a4731c01820d77d9f9b5a84c1bb92a9be94c62ae16c2fd53')
        with self.assertRaises(RuntimeError):php_snapshot(self.db,'sample')
        self.db.execute("UPDATE sites SET runtime='python-asgi' WHERE id=1")
        self.assertEqual(snapshot(self.db,'sample')[0].fingerprint,'8500f4967d427a7ee501226cf0a6508d87dd4632488bea96bdb36c4f206deabb')
