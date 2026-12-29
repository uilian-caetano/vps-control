import base64,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_registry import entry,change,render,validate,fingerprint


def key(byte):
    return "ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+byte*32).decode()


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.a=SiteSpec("alpha","alpha.example.net"); self.b=SiteSpec("bravo","bravo.example.net")
        self.records=change(change([],self.a,1001,1001,key(b"a")),self.b,1002,1002,key(b"b"))
    def test_identity_and_fingerprint(self):
        self.assertEqual(self.records[0]["fingerprint"],fingerprint(key(b"a")))
        altered=dict(self.records[0],user="root")
        with self.assertRaises(ValueError):validate([altered])
        with self.assertRaises(ValueError):change(self.records,self.a,1002,1001,key(b"c"))
        with self.assertRaises(ValueError):change(self.records,self.b,1002,1002,key(b"a"))
    def test_rotation_and_revocation(self):
        rotated=change(self.records,self.a,1001,1001,key(b"c"))
        self.assertEqual(rotated[1],self.records[1]);self.assertNotEqual(rotated[0],self.records[0])
        remaining=change(rotated,self.a,1001,1001)
        self.assertEqual(remaining,[self.records[1]])
        self.assertIsNone(render(change(remaining,self.b,1002,1002)))
    def test_service_requires_exact_mounts_and_loopback(self):
        out=render(self.records)
        self.assertIn("ListenAddress 127.0.0.1",out["config"])
        self.assertIn("ExecStartPre=/usr/sbin/sshd -t -f /etc/vps-control-sftp/sshd_config",out["unit"])
        for name in out["mounts"]:self.assertIn(name,out["unit"])
        self.assertEqual(set(out["keys"]),{self.a.user,self.b.user})
        self.assertEqual(out["keys"][self.a.user],key(b"a")+"\n")
