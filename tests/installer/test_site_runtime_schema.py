import sqlite3,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_runtime_schema import plan,migrate
from site_publication_inventory import snapshot

class SchemaMigrationTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:");self.addCleanup(self.db.close)
        self.db.executescript("PRAGMA application_id=0x56505343; PRAGMA user_version=5; PRAGMA foreign_keys=ON; CREATE TABLE administrators(id INTEGER PRIMARY KEY); INSERT INTO administrators VALUES(1);")
        self.db.executescript((Path(__file__).resolve().parents[2]/"database/migrations/005_sites_inventory.sql").read_text())
        self.db.executescript("""INSERT INTO sites VALUES(1,'sample','site.example.net','8.4',0,'reserved',1,123);
        INSERT INTO site_domains VALUES(8,1,'site.example.net',123),(9,1,'alias.example.net',124);""")
    def test_exact_plan_preserves_fingerprint_domains_and_rows(self):
        old=snapshot(self.db,"sample")[0];p=plan(self.db)
        self.assertEqual((p["sites"],p["domains"]),(1,2))
        self.assertEqual(migrate(self.db,p["digest"])["status"],"done")
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(),(6,))
        self.assertEqual(snapshot(self.db,"sample")[0],old)
        self.assertEqual(self.db.execute("SELECT runtime FROM sites").fetchone(),("php",))
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("UPDATE sites SET runtime='invalid'")
        self.db.rollback()
        with self.assertRaises(RuntimeError):migrate(self.db,p["digest"])
    def test_drift_refuses_without_mutation(self):
        p=plan(self.db);self.db.execute("UPDATE sites SET state='active'");self.db.commit()
        with self.assertRaises(RuntimeError):migrate(self.db,p["digest"])
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(),(5,))
        self.assertNotIn("runtime",[row[1] for row in self.db.execute("PRAGMA table_info(sites)")])
    def test_unknown_trigger_refused(self):
        self.db.executescript("CREATE TRIGGER extra AFTER UPDATE ON sites BEGIN SELECT 1; END;")
        with self.assertRaises(RuntimeError):plan(self.db)
