import base64,struct,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
import site_sftp_mixed_inventory as mixed
import site_sftp_registry as legacy
from site_sftp_store import projection as legacy_projection
from site_sftp_auth_policy import PAM_SERVICE

def key(byte):
    return "ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+byte*32).decode()

class MixedInventoryTests(unittest.TestCase):
    def setUp(self):
        self.a=SiteSpec("alpha","alpha.example.net");self.b=SiteSpec("bravo","bravo.example.net")
        self.hash="$2y$12$"+"A"*53;self.hash2="$2y$12$"+"B"*53
        self.old=[legacy.entry(self.a,1001,1001,key(b"a")),legacy.entry(self.b,1002,1002,key(b"b"))]
        self.value={"version":1,"records":self.old}
        self.records=mixed.decode(self.value)
    def test_legacy_format_and_projection_exact(self):
        self.assertEqual(mixed.encode(self.records),self.value)
        self.assertEqual(mixed.projection(self.records,{}),legacy_projection(self.old))
    def test_select_password_keeps_key_users_unchanged(self):
        updated=mixed.change(self.records,self.b,1002,1002,"password",self.hash)
        encoded=mixed.encode(updated)
        self.assertEqual(encoded["version"],2)
        self.assertEqual(mixed.decode(encoded),updated)
        self.assertEqual(updated[0],self.records[0])
        self.assertNotIn("key",updated[1]);self.assertNotIn("fingerprint",updated[1])
        self.assertNotIn(self.hash,json.dumps(encoded))
        rendered=mixed.projection(updated,{self.b.user:self.hash})
        self.assertEqual(rendered["keys/"+self.a.user],legacy_projection(self.old)["keys/"+self.a.user])
        self.assertNotIn("keys/"+self.b.user,rendered)
        self.assertEqual(rendered["passwords"],((self.b.user+":"+self.hash+"\n").encode(),0o600))
        self.assertNotIn(self.hash.encode(),rendered["sshd_config"][0])
        self.assertIn("pam/"+PAM_SERVICE,rendered)
        self.assertIn(b"Match User "+self.b.user.encode(),rendered["sshd_config"][0])
    def test_switch_back_to_key_and_revoke(self):
        updated=mixed.change(self.records,self.b,1002,1002,"password",self.hash)
        rotated=mixed.change(updated,self.b,1002,1002,"password",self.hash2)
        self.assertEqual(rotated[0],updated[0]);self.assertNotEqual(rotated[1],updated[1])
        with self.assertRaises(RuntimeError):mixed.projection(rotated,{self.b.user:self.hash})
        with self.assertRaises(RuntimeError):mixed.projection(rotated,{self.b.user:self.hash2,self.a.user:self.hash})
        back=mixed.change(rotated,self.b,1002,1002,"key",key(b"b"))
        self.assertEqual(back,self.records)
        revoked=mixed.change(updated,self.b,1002,1002)
        self.assertEqual(mixed.encode(revoked)["version"],1)
        self.assertNotIn("passwords",mixed.projection(revoked,{}))
        self.assertNotIn("pam/"+PAM_SERVICE,mixed.projection(revoked,{}))
    def test_reject_wrong_identity_duplicate_and_raw_password(self):
        with self.assertRaises(RuntimeError):mixed.change(self.records,self.a,1002,1001,"password",self.hash)
        with self.assertRaises(RuntimeError):mixed.change(self.records,self.a,1001,1001,"password","plaintext")
        updated=mixed.change(self.records,self.a,1001,1001,"password",self.hash)
        with self.assertRaises(RuntimeError):mixed.change(updated,self.b,1002,1002,"password",self.hash)
        with self.assertRaises(RuntimeError):mixed.change(updated,self.b,1002,1002,"both",self.hash)
        with self.assertRaises(RuntimeError):mixed.decode({"version":2,"records":self.records})
        with self.assertRaises(RuntimeError):mixed.validate([{**updated[0],"hash":self.hash}])
