import io,os,sqlite3,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_capture import capture
from site_backup_manifest import site_identity,verify_archive
from site_backup_writer import write_snapshot
from site_specs import SiteSpec
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def setUp(self):
        if os.geteuid()==0:self.skipTest('nonroot fixture required')
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name);self.source=self.base/'source';self.source.mkdir(mode=0o700)
        self.target=self.base/'target';self.target.mkdir(mode=0o700)
        (self.source/'public').mkdir(mode=0o700);(self.source/'data').mkdir(mode=0o700)
        (self.source/'public/index.php').write_bytes(b'fixture')
        self.db=self.source/'data/demo.sqlite3'
        with sqlite3.connect(self.db) as db:
            db.execute('CREATE TABLE demo(x INTEGER)');db.execute('INSERT INTO demo VALUES(42)')
        self.db.chmod(0o600)
        self.identity=site_identity(SiteSpec('demo','demo.test',local=True),1,100,os.geteuid(),runtime='php')
    def call(self,**kw):return capture(self.source,self.target,self.identity,guard=lambda:True,max_bytes=1024*1024,**kw)
    def test_source_unchanged_and_snapshot_archives(self):
        before=self.db.read_bytes();proof=self.call()
        self.assertEqual(self.db.read_bytes(),before)
        self.assertEqual(proof['files'],2);self.assertEqual(proof['sqlite_copies'],{'data/demo.sqlite3'})
        out=io.BytesIO();result=write_snapshot(self.target,out,self.identity,guard=lambda:True,sqlite_copies=proof['sqlite_copies'])
        out.seek(0);self.assertEqual(verify_archive(out,self.identity),result)
        self.assertEqual(result['files'],2)
    def test_extended_sqlite_capture_still_disabled(self):
        for suffix in (".db",".sqlite"):
            path=self.db.with_suffix(suffix)
            path.write_bytes(self.db.read_bytes());path.chmod(0o600)
            other=self.base/("target"+suffix);other.mkdir(mode=0o700)
            with self.assertRaises(TransactionError):
                capture(self.source,other,self.identity,guard=lambda:True,max_bytes=1024*1024)
            self.assertEqual(path.read_bytes(),self.db.read_bytes())
            path.unlink()
    def test_extended_capture_and_writer_only_when_explicitly_enabled(self):
        for suffix in (".db",".sqlite"):
            path=self.db.with_suffix(suffix)
            path.write_bytes(self.db.read_bytes());path.chmod(0o600)
        ordinary=self.source/"data/legacy.db";ordinary.write_bytes(b"ordinary data");ordinary.chmod(0o600)
        originals={f.name:f.read_bytes() for f in (self.source/"data").iterdir()}
        proof=self.call(extended_sqlite=True)
        self.assertEqual(proof["sqlite_copies"],{"data/demo.sqlite3","data/demo.sqlite","data/demo.db"})
        self.assertEqual(proof["files"],5)
        with self.assertRaises(TransactionError):
            write_snapshot(self.target,io.BytesIO(),self.identity,guard=lambda:True,sqlite_copies=proof["sqlite_copies"])
        stream=io.BytesIO()
        expected=write_snapshot(self.target,stream,self.identity,guard=lambda:True,sqlite_copies=proof["sqlite_copies"],extended_sqlite=True)
        stream.seek(0);self.assertEqual(verify_archive(stream,self.identity),expected)
        self.assertEqual({f.name:f.read_bytes() for f in (self.source/"data").iterdir()},originals)
        self.assertEqual((self.target/"data/legacy.db").read_bytes(),b"ordinary data")
    def test_refuse_live_sidecar_and_unknown_scopes(self):
        (self.source/'data/demo.sqlite3-wal').write_bytes(b'fixture')
        with self.assertRaises(TransactionError):self.call()
        self.assertFalse((self.target/'data/demo.sqlite3').exists())
    def test_refuse_symlink_and_hardlink(self):
        (self.source/'data/escape').symlink_to('/etc/passwd')
        with self.assertRaises(TransactionError):self.call()
    def test_refuse_small_capacity_and_overlapping_target(self):
        with self.assertRaises(TransactionError):capture(self.source,self.target,self.identity,guard=lambda:True,max_bytes=1)
        with self.assertRaises(TransactionError):capture(self.source,self.source,self.identity,guard=lambda:True,max_bytes=1024)
    def test_diagnostic_logs_are_private_and_not_archived(self):
        log=self.source/"log";log.mkdir(mode=0o700);(log/"php-error.log").write_text("private error")
        proof=self.call();self.assertEqual(proof["files"],2)
        self.assertFalse((self.target/"log").exists());self.assertEqual((log/"php-error.log").read_text(),"private error")
    def test_unsafe_diagnostic_scope_refused(self):
        (self.source/"log").symlink_to(self.source/"data",target_is_directory=True)
        with self.assertRaises(TransactionError):self.call()
    def test_python_derived_venv_needs_explicit_proof(self):
        self.identity={**self.identity,'runtime':'python-wsgi'}
        (self.source/'app').mkdir(mode=0o700);(self.source/'app/.venv').mkdir(mode=0o700)
        (self.source/'app/main.py').write_bytes(b'app')
        with self.assertRaises(TransactionError):self.call()
        other=self.base/'other';other.mkdir(mode=0o700)
        proof=capture(self.source,other,self.identity,guard=lambda:True,max_bytes=1024*1024,
                      derived_venv=lambda fd,name,info: name=='.venv')
        self.assertEqual(proof['files'],3)
        self.assertFalse((other/'app/.venv').exists())
if __name__=='__main__':unittest.main()
