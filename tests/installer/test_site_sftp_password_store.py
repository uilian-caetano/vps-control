import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_mixed_inventory import change,projection
from site_sftp_password_store import parse,read

class PasswordStoreTests(unittest.TestCase):
    def setUp(self):
        self.a=SiteSpec("one","one.example.net");self.b=SiteSpec("two","two.example.net")
        self.hash="$2y$12$"+"A"*53;self.hash2="$2y$12$"+"B"*53
        self.records=change(change([],self.a,1001,1001,"password",self.hash),self.b,1002,1002,"password",self.hash2)
        self.hashes={self.a.user:self.hash,self.b.user:self.hash2}
        self.data=projection(self.records,self.hashes)["passwords"][0]
    def test_exact_parse_refuses_duplicates_and_wrong_hash(self):
        self.assertEqual(parse(self.data,self.records),self.hashes)
        for value in (self.data.splitlines()[0]+b"\n",self.data+self.data,self.data.replace(b"A"*53,b"C"*53),
                      self.data.replace(b"\n",b"\r\n"),self.data+b"\n",self.data[::-1]):
            with self.assertRaises((ValueError,RuntimeError)):parse(value,self.records)
    def test_private_owner_mode_and_no_symlinks(self):
        with tempfile.TemporaryDirectory() as root:
            config=Path(root);path=config/"passwords"
            path.write_bytes(self.data);path.chmod(0o600)
            self.assertEqual(read(config,self.records),self.hashes)
            with self.assertRaises(RuntimeError):read(config,[])
            path.chmod(0o644)
            with self.assertRaises(RuntimeError):read(config,self.records)
            path.unlink();external=config/"other";external.write_bytes(self.data);external.chmod(0o600);path.symlink_to(external)
            with self.assertRaises(OSError):read(config,self.records)
            path.unlink();self.assertEqual(read(config,[]),{})
