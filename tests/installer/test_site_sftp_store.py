import base64,os,struct,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_registry import change
from site_sftp_store import read_registry,commit_registry,stage_projection,verify_projection,REGISTRY


def key(byte):return "ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+byte*32).decode()

@unittest.skipUnless(os.name=='posix','POSIX registry permissions')
class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.state=Path(self.temp.name)
        self.a=SiteSpec('alpha','alpha.example.net');self.b=SiteSpec('bravo','bravo.example.net')
        self.one=change([],self.a,1001,1001,key(b'a'));self.two=change(self.one,self.b,1002,1002,key(b'b'))
    def test_registry_cas_and_revoke(self):
        self.assertEqual(read_registry(self.state),[]);self.assertEqual(commit_registry(self.state,[],self.one),self.one)
        self.assertEqual((self.state/REGISTRY).stat().st_mode&0o777,0o600)
        with self.assertRaises(RuntimeError):commit_registry(self.state,[],self.two)
        self.assertEqual(commit_registry(self.state,self.one,self.two),self.two)
        remaining=change(self.two,self.a,1001,1001);self.assertEqual(commit_registry(self.state,self.two,remaining),remaining);self.assertEqual(read_registry(self.state),[self.two[1]])
    def test_registry_rejects_symlink_permissions_and_hardlink(self):
        commit_registry(self.state,[],self.one);p=self.state/REGISTRY;p.chmod(0o644)
        with self.assertRaises(RuntimeError):read_registry(self.state)
        p.chmod(0o600);link=self.state/'hard';os.link(p,link)
        with self.assertRaises(RuntimeError):read_registry(self.state)
        link.unlink();p.rename(self.state/'real');p.symlink_to(self.state/'real')
        with self.assertRaises(OSError):read_registry(self.state)
    def test_projection_exact_and_empty(self):
        stage=self.state/'next';files=stage_projection(stage,self.two);self.assertTrue(verify_projection(stage,self.two))
        self.assertEqual((stage/'keys'/self.a.user).read_text(),key(b'a')+'\n');self.assertNotEqual((stage/'keys'/self.a.user).read_text(),(stage/'keys'/self.b.user).read_text())
        self.assertIn('ListenAddress 127.0.0.1',(stage/'sshd_config').read_text())
        (stage/'keys'/'root').write_text('extra')
        with self.assertRaises(RuntimeError):verify_projection(stage,self.two)
        (stage/'keys'/'root').unlink();(stage/'keys'/self.a.user).write_text(key(b'b')+'\n')
        with self.assertRaises(RuntimeError):verify_projection(stage,self.two)
        empty=self.state/'empty';self.assertEqual(stage_projection(empty,[]),{});self.assertTrue(verify_projection(empty,[]));self.assertFalse((empty/'sshd_config').exists())
