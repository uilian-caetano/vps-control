import hashlib,io,json,os,pwd,sqlite3,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import site_runtime_maintenance as maintenance
from site_runtime_schema import plan,evidence
JOB="12345678-1234-1234-1234-123456789012"

class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.db=self.root/"panel.sqlite3"
        with sqlite3.connect(self.db) as db:
            db.executescript("PRAGMA application_id=0x56505343; PRAGMA user_version=5; PRAGMA foreign_keys=ON; CREATE TABLE administrators(id INTEGER PRIMARY KEY); INSERT INTO administrators VALUES(1);")
            db.executescript((Path(__file__).resolve().parents[2]/"database/migrations/005_sites_inventory.sql").read_text())
            db.executescript("INSERT INTO sites VALUES(1,'sample','example.net','8.4',0,'reserved',1,123); INSERT INTO site_domains VALUES(1,1,'example.net',123);")
            self.digest=plan(db)["digest"];self.before=evidence(db)
        self.db.chmod(0o600)
        self.stage=self.root/("schema6-stage-"+JOB);self.stage.mkdir(mode=0o700)
        self.user=pwd.getpwuid(os.geteuid()).pw_name
    def child(self,authorization):
        output=io.StringIO()
        with patch.object(maintenance,"DB",self.db),patch.object(maintenance.inventory,"PANEL",self.user),patch("sys.stdin",io.StringIO(authorization)),redirect_stdout(output):
            maintenance.child(JOB,self.digest)
        return [json.loads(line) for line in output.getvalue().splitlines()]
    def test_child_migrates_only_after_verified_backup_handshake(self):
        messages=self.child("APPLY "+self.digest+"\n")
        self.assertEqual(messages[0]["status"],"backup-ready")
        self.assertEqual(messages[1],{"status":"done","digest":self.digest})
        backup=self.stage/"panel.sqlite3"
        self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(),messages[0]["sha256"])
        with sqlite3.connect(backup) as saved,sqlite3.connect(self.db) as current:
            saved.execute("PRAGMA foreign_keys=ON");current.execute("PRAGMA foreign_keys=ON")
            self.assertEqual(saved.execute("PRAGMA user_version").fetchone(),(5,))
            self.assertEqual(current.execute("PRAGMA user_version").fetchone(),(6,))
            self.assertEqual(evidence(saved),self.before);self.assertEqual(evidence(current),self.before)
        root_copy=self.root/"saved.sqlite3";info=self.stage.lstat()
        digest=maintenance.copy_backup(self.stage,info,os.geteuid(),root_copy,messages[0]["sha256"])
        self.assertEqual(root_copy.read_bytes(),backup.read_bytes())
        maintenance.cleanup_stage(self.stage,info,os.geteuid(),digest)
        self.assertFalse(self.stage.exists());self.assertTrue(root_copy.exists())
    def test_no_confirmation_no_schema_change(self):
        with self.assertRaises(RuntimeError):self.child("NO\n")
        with sqlite3.connect(self.db) as current:self.assertEqual(current.execute("PRAGMA user_version").fetchone(),(5,))
        self.assertTrue((self.stage/"panel.sqlite3").exists())
    def test_symlink_backup_refused(self):
        (self.stage/"panel.sqlite3").symlink_to(self.db)
        with self.assertRaises(OSError):maintenance.copy_backup(self.stage,self.stage.lstat(),os.geteuid(),self.root/"copy",self.digest)

    def test_queue_excludes_only_exact_current_maintenance_request(self):
        queue=self.root/"queue";queue.mkdir()
        current=queue/(JOB+".hosting-request");current.touch()
        with patch.object(maintenance,"QUEUE",queue):
            self.assertTrue(maintenance.pending_jobs())
            self.assertFalse(maintenance.pending_jobs(JOB))
            other=queue/"other.data-request";other.touch()
            self.assertTrue(maintenance.pending_jobs(JOB))

    def test_sanitized_worker_plan_result(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
        from hosting_worker import schema_result
        plan_value={"from":5,"to":6,"sites":1,"domains":2,"digest":"a"*64,"approval":"b"*64,"active_build":196,"rollback_build":195}
        self.assertEqual(schema_result(plan_value,"schema-plan"),{"status":"done","schema_plan":plan_value})
        for bad in (plan_value|{"secret":"x"},plan_value|{"rollback_build":191},plan_value|{"approval":"bad"}):
            with self.assertRaises(ValueError):schema_result(bad,"schema-plan")
        done={"status":"done","from":5,"to":6,"sites":1}
        self.assertEqual(schema_result(done,"schema-apply"),{"status":"done","schema_migrated":done})
