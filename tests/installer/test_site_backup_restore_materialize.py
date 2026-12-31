import hashlib,io,json,os,sqlite3,stat,sys,tempfile,unittest,zipfile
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
    def test_stage_materialize_and_live_proof_for_legacy_and_extended_sqlite(self):
        from site_backup_restore_stage import stage
        from site_backup_restore_verify_live import verify
        from site_backup_writer import info_for,write_snapshot
        from site_backup_manifest import verify_archive
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);a,b,site,_,args=self.fixture(base)
            payloads={}
            for name,kind,content in (("data/demo.sqlite3","sqlite-copy",(a/"data/demo.sqlite3").read_bytes()),
                ("data/app.db","sqlite-copy",(a/"data/demo.sqlite3").read_bytes()),
                ("data/app.sqlite","sqlite-copy",(a/"data/demo.sqlite3").read_bytes()),
                ("data/old.db","file",b"ordinary old non-SQLite"),
                ("public/index.php","file",(a/"public/index.php").read_bytes()),
                ("public/empty.sqlite","file",b"")):
                payloads[name]=(kind,content)
            rows=[{"path":name,"size":len(content),"sha256":hashlib.sha256(content).hexdigest(),"kind":kind}
                  for name,(kind,content) in sorted(payloads.items())]
            raw=json.dumps(manifest(site,rows,directories=["data","public"]),sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
            archive=io.BytesIO()
            with zipfile.ZipFile(archive,"w") as z:
                for name,(_,content) in payloads.items():z.writestr(info_for(name),content)
                z.writestr(info_for("manifest.json"),raw)
            stage_dir=base/"staged";stage_dir.mkdir(mode=0o700)
            receipt=stage(archive,stage_dir,site,guard=lambda:True)
            expected=hashlib.sha256(raw).hexdigest()
            result=materialize(stage_dir,b,site,expected,guard=lambda:True,max_bytes=1<<20,
                               source_inode=(stage_dir.stat().st_dev,stage_dir.stat().st_ino),target_inode=args["target_inode"])
            self.assertEqual(result,{**receipt,"manifest_sha256":expected})
            # Match live promotion metadata using this synthetic UID/GID.
            b.chmod(0o750);(b/"public").chmod(0o750)
            for p in (b/"public").iterdir():p.chmod(0o640)
            live=verify(b,site,result,["data","public"],guard=lambda:True,
                        live_inode=args["target_inode"],site_gid=os.getegid(),www_gid=os.getegid())
            self.assertEqual(live,result)
            for suffix in ("db","sqlite"):
                db=sqlite3.connect(b/("data/app."+suffix))
                try:self.assertEqual(db.execute("SELECT x FROM sample").fetchone(),(5,))
                finally:db.close()
            self.assertEqual((b/"data/old.db").read_bytes(),b"ordinary old non-SQLite")
            # The producer remains deliberately unable to create an extended
            # archive at this staged-read-only build.
            with self.assertRaises(TransactionError):
                write_snapshot(stage_dir,io.BytesIO(),site,guard=lambda:True,sqlite_copies={"data/demo.sqlite3","data/app.db","data/app.sqlite"})
    def test_symlink_and_wrong_digest_refused(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,site,digest,args=self.fixture(Path(d))
            (a/"public/link").symlink_to(a/"public/index.php")
            with self.assertRaises(TransactionError):materialize(a,b,site,digest,**args)
        with tempfile.TemporaryDirectory() as d:
            a,b,site,digest,args=self.fixture(Path(d))
            with self.assertRaises(TransactionError):materialize(a,b,site,"0"*64,**args)
if __name__=="__main__":unittest.main()
