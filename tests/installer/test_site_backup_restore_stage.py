import io,os,sqlite3,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_restore_stage import stage
from site_backup_writer import write_snapshot
from site_backup_manifest import site_identity
from site_specs import SiteSpec
from site_sqlite import copy_database
from site_hosting_transaction import TransactionError

class Tests(unittest.TestCase):
    def setUp(self):
        if os.geteuid()==0:self.skipTest('fixture UID must not be root')
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name);self.source=self.base/'source';self.source.mkdir(mode=0o700)
        self.target=self.base/'target';self.target.mkdir(mode=0o700)
        (self.source/'public').mkdir(mode=0o700)
        (self.source/'public/index.php').write_bytes(b'fixture')
        self.identity=site_identity(SiteSpec('demo','demo.test',local=True),1,100,os.geteuid(),runtime='php')
    def archive(self,copies=None):
        stream=io.BytesIO();write_snapshot(self.source,stream,self.identity,guard=lambda:True,sqlite_copies=copies or set());stream.seek(0);return stream
    def test_stage_and_no_overwrite(self):
        stream=self.archive()
        self.assertEqual(stage(stream,self.target,self.identity,guard=lambda:True),{'files':1,'total_bytes':7})
        self.assertEqual((self.target/'public/index.php').read_bytes(),b'fixture')
        self.assertEqual((self.target/'public/index.php').stat().st_mode&0o777,0o600)
        stream.seek(0)
        with self.assertRaises(TransactionError):stage(stream,self.target,self.identity,guard=lambda:True)
    def test_identity_or_boundary_refusal_before_writing(self):
        stream=self.archive();other={**self.identity,'site_id':2}
        with self.assertRaises(TransactionError):stage(stream,self.target,other,guard=lambda:True)
        self.assertFalse(list(self.target.iterdir()))
        with self.assertRaises(TransactionError):stage(stream,self.target,self.identity,guard=lambda:False)
        self.assertFalse(list(self.target.iterdir()))
    def test_empty_directories_preserved_even_when_no_files(self):
        (self.source/'public/index.php').unlink()
        (self.source/'public/empty').mkdir(mode=0o700)
        (self.source/'public/empty/sub').mkdir(mode=0o700)
        result=stage(self.archive(),self.target,self.identity,guard=lambda:True)
        self.assertEqual(result,{'files':0,'total_bytes':0})
        self.assertTrue((self.target/'public/empty/sub').is_dir())
        self.assertEqual((self.target/'public/empty/sub').stat().st_mode&0o777,0o700)
    def test_exact_inode_capacity_and_cancel(self):
        i=self.target.stat()
        with self.assertRaises(TransactionError):
            stage(self.archive(),self.target,self.identity,guard=lambda:True,expected_inode=(i.st_dev,i.st_ino+1))
        self.assertFalse(list(self.target.iterdir()))
        with self.assertRaises(TransactionError):
            stage(self.archive(),self.target,self.identity,guard=lambda:True,max_bytes=1)
        self.assertFalse(list(self.target.iterdir()))
        counter=[0]
        def gate():
            counter[0]+=1
            return counter[0]<4
        with self.assertRaises(TransactionError):
            stage(self.archive(),self.target,self.identity,guard=gate,expected_inode=(i.st_dev,i.st_ino))
        self.assertFalse((self.target/'public/index.php').exists())

    def test_sqlite_quick_check(self):
        (self.source/'data').mkdir(mode=0o700)
        live=self.base/'live.sqlite3'
        with sqlite3.connect(live) as db:db.execute('CREATE TABLE demo(x INTEGER)');db.execute('INSERT INTO demo VALUES(42)')
        live.chmod(0o600)
        copy_database(live,self.source/'data/demo.sqlite3')
        stage(self.archive({'data/demo.sqlite3'}),self.target,self.identity,guard=lambda:True)
        with sqlite3.connect(self.target/'data/demo.sqlite3') as db:self.assertEqual(db.execute('SELECT x FROM demo').fetchone(),(42,))
if __name__=='__main__':unittest.main()
