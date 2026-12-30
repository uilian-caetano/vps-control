import io,os,sqlite3,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_writer import write_snapshot
from site_backup_manifest import site_identity,verify_archive
from site_specs import SiteSpec
from site_sqlite import copy_database
from site_hosting_transaction import TransactionError

class Tests(unittest.TestCase):
    def setUp(self):
        if os.geteuid()==0:self.skipTest('writer must run as non-root fixture UID')
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);(self.root/'public').mkdir(mode=0o700);(self.root/'data').mkdir(mode=0o700)
        (self.root/'public/index.php').write_bytes(b'fixture')
        self.identity=site_identity(SiteSpec('demo','demo.test',local=True),1,100,os.geteuid(),runtime='php')
    def test_archive_and_guard(self):
        out=io.BytesIO();self.assertEqual(write_snapshot(self.root,out,self.identity,guard=lambda:True,sqlite_copies=set()),{'files':1,'total_bytes':7})
        out.seek(0);self.assertEqual(verify_archive(out,self.identity),{'files':1,'total_bytes':7})
        with self.assertRaises(TransactionError):write_snapshot(self.root,io.BytesIO(),self.identity,guard=lambda:False,sqlite_copies=set())
    def test_refuse_link_unproved_db_and_extra_scope(self):
        file=self.root/'public/link';file.symlink_to('/etc/passwd')
        with self.assertRaises(TransactionError):write_snapshot(self.root,io.BytesIO(),self.identity,guard=lambda:True,sqlite_copies=set())
        file.unlink();db=self.root/'data/sample.sqlite3';db.write_bytes(b'SQLite format 3\x00')
        with self.assertRaises(TransactionError):write_snapshot(self.root,io.BytesIO(),self.identity,guard=lambda:True,sqlite_copies=set())
        db.unlink();(self.root/'unmanaged').mkdir()
        with self.assertRaises(TransactionError):write_snapshot(self.root,io.BytesIO(),self.identity,guard=lambda:True,sqlite_copies=set())
    def test_consistent_sqlite_copy_in_snapshot(self):
        with tempfile.TemporaryDirectory() as live:
            source=Path(live)/'source.sqlite3'
            with sqlite3.connect(source) as db:db.execute('CREATE TABLE items(value INTEGER)');db.execute('INSERT INTO items VALUES(42)')
            source.chmod(0o600)
            target=self.root/'data/copy.sqlite3';copy_database(source,target)
            out=io.BytesIO();summary=write_snapshot(self.root,out,self.identity,guard=lambda:True,sqlite_copies={'data/copy.sqlite3'})
            self.assertEqual(summary['files'],2);out.seek(0);self.assertEqual(verify_archive(out,self.identity),summary)
    def test_guard_recheck_and_hardlink(self):
        calls=iter([True,False])
        with self.assertRaises(TransactionError):write_snapshot(self.root,io.BytesIO(),self.identity,guard=lambda:next(calls),sqlite_copies=set())
        os.link(self.root/'public/index.php',self.root/'public/other')
        with self.assertRaises(TransactionError):write_snapshot(self.root,io.BytesIO(),self.identity,guard=lambda:True,sqlite_copies=set())
if __name__=='__main__':unittest.main()
