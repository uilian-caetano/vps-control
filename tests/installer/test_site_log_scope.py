import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_log_scope import initialize,tail,path_status,canonical_root,prepare_file,rotate,MAX_FILE,RETAIN,replace_projection
from site_specs import SiteSpec

@unittest.skipIf(os.name!="posix" or os.geteuid()==0,"requires disposable nonroot scope")
class LogScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/"site";self.root.mkdir(mode=0o750)
        self.uid=os.geteuid();self.gid=os.getegid()
    def tearDown(self):self.tmp.cleanup()
    def init(self):return initialize(self.root,self.uid,self.gid)
    def test_private_scope_and_bounded_tail(self):
        self.assertTrue(self.init())
        self.assertTrue(self.init())
        self.assertEqual((self.root/"log").stat().st_mode&0o777,0o700)
        p=self.root/"log/php-error.log";p.write_bytes(b"a"*65536+b"test");p.chmod(0o600)
        self.assertEqual(tail(self.root,self.uid,self.gid,p.name,limit=4),b"test")
        self.assertEqual(path_status(self.root,self.uid,self.gid)["bytes"],65540)
        self.assertEqual(tail(self.root,self.uid,self.gid,"python-error.log"),b"")
    def test_refuse_symlink_and_hardlink(self):
        self.init();other=self.root/"other";other.write_text("private");other.chmod(0o600)
        p=self.root/"log/php-error.log";p.symlink_to(other)
        with self.assertRaises(OSError):tail(self.root,self.uid,self.gid,p.name)
        p.unlink();os.link(other,p)
        with self.assertRaises(RuntimeError):tail(self.root,self.uid,self.gid,p.name)
        p.unlink();p.write_text("x");p.chmod(0o644)
        with self.assertRaises(RuntimeError):tail(self.root,self.uid,self.gid,p.name)
    def test_wrong_uid_and_path(self):
        self.init()
        with self.assertRaises(RuntimeError):tail(self.root,self.uid,self.gid,"../data")
        with self.assertRaises(RuntimeError):initialize(self.root,self.uid+1,self.gid)
        self.assertEqual(str(canonical_root(SiteSpec("alpha","alpha.example.net"))),"/srv/vps-control/sites/alpha")
    def test_refuse_replaced_directory(self):
        other=self.root/"other";other.mkdir(mode=0o700)
        (self.root/"log").symlink_to(other,target_is_directory=True)
        with self.assertRaises(OSError):self.init()

    def test_rotate_php_preserves_recent_content(self):
        prepare_file(self.root,self.uid,self.gid,"php-error.log")
        p=self.root/"log/php-error.log"
        self.assertEqual(p.stat().st_mode&0o777,0o600)
        self.assertEqual(rotate(self.root,self.uid,self.gid,p.name),"within-limit")
        p.write_bytes(b"x"*MAX_FILE+b"\nlast-error\n")
        self.assertEqual(rotate(self.root,self.uid,self.gid,p.name),"rotated")
        self.assertEqual(p.read_bytes(),b"last-error\n")
        self.assertFalse(any(x.name.startswith(".rotate-") for x in p.parent.iterdir()))
        self.assertEqual(p.stat().st_mode&0o777,0o600)
        with self.assertRaises(RuntimeError):rotate(self.root,self.uid,self.gid,"python-error.log")

    def test_projection_is_bounded_and_cannot_overwrite_app_or_symlink(self):
        replace_projection(self.root,self.uid,self.gid,"python-error.log",b"first")
        replace_projection(self.root,self.uid,self.gid,"python-error.log",b"second")
        self.assertEqual(tail(self.root,self.uid,self.gid,"python-error.log"),b"second")
        with self.assertRaises(RuntimeError):replace_projection(self.root,self.uid,self.gid,"application.log",b"bad")
        with self.assertRaises(RuntimeError):replace_projection(self.root,self.uid,self.gid,"python-error.log",b"x"*(RETAIN+1))
        p=self.root/"log/python-error.log";p.unlink();p.symlink_to("/etc/passwd")
        with self.assertRaises(OSError):replace_projection(self.root,self.uid,self.gid,"python-error.log",b"bad")
        self.assertTrue(p.is_symlink())
