import sys,unittest,base64,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_alias_assets import assets,names_record,read_names
from site_sftp_login_names import allocate
from site_sftp_mixed_inventory import entry
from site_hosting_transaction import TransactionError

A=SiteSpec("alpha","alpha.test",local=True);B=SiteSpec("beta","beta.test",local=True)
# Format-valid synthetic digest; no password is used in these unit tests.
HASH="$2y$12$"+"a"*53
KEY="ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+b"z"*32).decode()
RECS=[entry(A,1001,1001,"password",HASH),entry(B,1002,1002,"key",KEY)]
SITES=[(A,1001,1001),(B,1002,1002)]
P=[("root","x",0,0,"root","/root","/bin/bash"),("sshd","x",996,65534,"","/run/sshd","/usr/sbin/nologin"),
   (A.user,"x",1001,1001,"","/nonexistent","/usr/sbin/nologin"),(B.user,"x",1002,1002,"","/nonexistent","/usr/sbin/nologin")]
G=[("root","x",0,()),("nogroup","x",65534,()),(A.user,"x",1001,()),(B.user,"x",1002,())]
N=names_record(RECS,allocate(SITES,{p[0] for p in P}))
class Tests(unittest.TestCase):
    def runp(self,rec=N,hashes={A.user:HASH},passwd=P,records=RECS):
        return assets(records,hashes,rec,passwd,G,{r["user"] for r in records},day=20000)
    def test_exact_mapping_and_no_secret_manifest(self):
        files,m=self.runp();self.assertEqual(files["passwords"],(("alpha:"+HASH+"\n").encode(),0o600))
        self.assertNotIn(HASH,str(m));self.assertNotIn("passwords",m["files"])
        self.assertIn(b"Match User alpha",files["sshd_config"][0]);self.assertIn(b"/vps-site-alpha",files["sshd_config"][0])
    def test_reject_stale_credential_and_identity(self):
        with self.assertRaises((RuntimeError,ValueError)):self.runp(hashes={A.user:"$2y$12$"+"b"*53})
        with self.assertRaises((RuntimeError,ValueError)):self.runp(passwd=P+[("alpha","x",1003,1003,"","/home/a","/bin/bash")])
        rec={"version":1,"names":[{**N["names"][0],"uid":9999},N["names"][1]]}
        with self.assertRaises((RuntimeError,ValueError)):self.runp(rec=rec)
    def test_revoke_password_removes_projection(self):
        rec=names_record([RECS[1]],{B.slug:read_names(N,RECS)[B.slug]})
        files,m=self.runp(rec=rec,hashes={},records=[RECS[1]])
        self.assertNotIn("passwords",files);self.assertFalse(m["password_projection"])
        self.assertNotIn(b"alpha",files["passwd"][0])
