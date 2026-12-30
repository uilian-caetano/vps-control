import hashlib,json,os,sqlite3,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_restore_materialize import materialize
from site_backup_manifest import manifest
from site_hosting_transaction import TransactionError
@unittest.skipIf(os.geteuid()==0,"test requires non-root UID")
class Tests(unittest.TestCase):
    def fixture(self,base):
        source=base/"snapshot";target=base/"candidate"
        for p in (source,target,source/"public",source/"data"):p.mkdir(mode=0o700)
        (source/"public/index.php").write_bytes(b"synthetic PHP");(source/"public/index.php").chmod(0o600)
        db=source/"data/demo.sqlite3"
        with sqlite3.connect(db) as conn:conn.execute("CREATE TABLE sample(x)");conn.execute("INSERT INTO sample VALUES(5)")
        db.chmod(0o600)
        ident={"slug":"demo","domain":"demo.test","site_id":1,"created_at":1,"uid":os.geteuid(),"runtime":"php"}
        rows=[]
        for name,kind in (("data/demo.sqlite3","sqlite-copy"),("public/index.php","file")):
            raw=(source/name).read_bytes();rows.append({"path":name,"size":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"kind":kind})
        canonical=json.dumps(manifest(ident,rows,directories=["data","public"]),ensure_ascii=True,sort_keys=True,separators=(",",":")).encode("ascii")
        args=dict(guard=lambda:True,max_bytes=1024*1024,source_inode=(source.stat().st_dev,source.stat().st_ino),target_inode=(target.stat().st_dev,target.stat().st_ino))
        return source,target,ident,hashlib.sha256(canonical).hexdigest(),args
    def test_materialization_and_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,site,digest,args=self.fixture(Path(d))
            result=materialize(a,b,site,digest,**args)
            self.assertEqual(result["files"],2);self.assertEqual((b/"public/index.php").read_bytes(),b"synthetic PHP")
            with sqlite3.connect(b/"data/demo.sqlite3") as conn:self.assertEqual(conn.execute("SELECT x FROM sample").fetchone(),(5,))
    def test_symlink_and_wrong_digest_refused(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,site,digest,args=self.fixture(Path(d))
            (a/"public/link").symlink_to(a/"public/index.php")
            with self.assertRaises(TransactionError):materialize(a,b,site,digest,**args)
        with tempfile.TemporaryDirectory() as d:
            a,b,site,digest,args=self.fixture(Path(d))
            with self.assertRaises(TransactionError):materialize(a,b,site,"0"*64,**args)
if __name__=="__main__":unittest.main()
