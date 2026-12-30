import base64,struct,json,sys,tempfile,unittest,shutil,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_mixed_inventory import change
from site_sftp_mixed_store import commit_registry,read_registry
from site_sftp_mixed_lifecycle import coordinator
from site_sftp_mixed_sshd import verify_candidate
from site_sftp_auth_policy import config

JOB="12345678-1234-1234-1234-123456789012"
def key(byte):
    return "ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+byte*32).decode()

class Runtime:
    def __init__(self,old,hashes,fail=False,rollback=False):
        self.records=old;self.hashes=hashes;self.calls=[];self.fail=fail;self.rollback=rollback
    def verify(self,r,h):
        self.calls.append("verify")
        if (r,h)!=(self.records,self.hashes):raise RuntimeError("projection mismatch")
    def preflight(self,a,b):self.calls.append("preflight")
    def admin_unchanged(self):self.calls.append("admin")
    def switch(self,a,b,h1,h2,path):
        self.calls.append("switch");self.records=b;self.hashes=h2
        if self.fail:raise RuntimeError("synthetic switch")
    def restore(self,a,b,h1,h2,path):
        self.calls.append("restore")
        if self.rollback:raise RuntimeError("synthetic rollback")
        self.records=a;self.hashes=h1

class MixedLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.a=SiteSpec("alpha","alpha.test",local=True)
        self.hash="$2y$12$"+"A"*53
        self.old=change([],self.a,1001,1001,"key",key(b"a"))
        self.new=change(self.old,self.a,1001,1001,"password",self.hash)
        self.hashes={self.a.user:self.hash}
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.state=Path(self.temp.name);self.state.chmod(0o700)
        commit_registry(self.state,[],self.old)
    def run_coordinator(self,runtime):
        with patch("site_sftp_mixed_lifecycle.read_passwords",return_value={}):
            return coordinator(self.state,self.old,self.new,{},self.hashes,JOB,runtime)
    def marker(self):return self.state/"transactions"/JOB/"lifecycle.json"
    def test_commit_order_and_no_hash_in_journal(self):
        runtime=Runtime(self.old,{})
        self.assertEqual(self.run_coordinator(runtime),{"status":"done","changed":True})
        self.assertEqual(runtime.calls,["verify","preflight","switch","verify","admin"])
        self.assertEqual(read_registry(self.state),self.new)
        self.assertNotIn(self.hash,self.marker().read_text())
    def test_failed_switch_restores_registry_and_proves_admin(self):
        runtime=Runtime(self.old,{},fail=True)
        with self.assertRaises(RuntimeError):self.run_coordinator(runtime)
        self.assertEqual(read_registry(self.state),self.old)
        self.assertEqual(json.loads(self.marker().read_text())["status"],"rolled_back")
        self.assertEqual(runtime.calls[-3:],["restore","verify","admin"])
    def test_inconclusive_rollback_blocks_replay(self):
        runtime=Runtime(self.old,{},fail=True,rollback=True)
        with self.assertRaises(RuntimeError):self.run_coordinator(runtime)
        self.assertEqual(json.loads(self.marker().read_text())["status"],"review")
        with self.assertRaises(RuntimeError):self.run_coordinator(Runtime(self.old,{}))
    def test_recover_only_exact_uncommitted_first_password(self):
        from types import SimpleNamespace
        from site_sftp_mixed_inventory import projection
        from site_sftp_files import manifest
        from site_sftp_mixed_lifecycle import interrupted_first_grant
        commit_registry(self.state,self.old,[])
        folder=self.state/"transactions"/JOB;folder.parent.mkdir(mode=0o700);folder.mkdir(mode=0o700)
        forward=folder/"forward";forward.mkdir(mode=0o700)
        row={"status":"review","old":[],"new":self.new}
        marker=folder/"lifecycle.json";marker.write_text(json.dumps(row));marker.chmod(0o600)
        files=projection(self.new,self.hashes)
        marker=forward/"transaction.json";marker.write_text(json.dumps({"status":"staged","old":manifest({}),"new":manifest(files)}));marker.chmod(0o600)
        conf=forward/"sshd_config";conf.write_bytes(files["sshd_config"][0]);conf.chmod(0o600)
        load=lambda _: (SimpleNamespace(site=self.a,fingerprint="a"*64),None,None)
        lookup=lambda _: (self.a,1001,1001)
        with patch("site_sftp_mixed_lifecycle.read_passwords",return_value=self.hashes):
            self.assertEqual(interrupted_first_grant(self.state,self.a.slug,"a"*64,load=load,lookup=lookup),(folder,row,self.new,self.hashes))
            with self.assertRaises(RuntimeError):interrupted_first_grant(self.state,self.a.slug,"b"*64,load=load,lookup=lookup)
            conf.write_text("different")
            with self.assertRaises(RuntimeError):interrupted_first_grant(self.state,self.a.slug,"a"*64,load=load,lookup=lookup)
            conf.write_bytes(files["sshd_config"][0])
            (folder/"rollback").mkdir()
            with self.assertRaises(RuntimeError):interrupted_first_grant(self.state,self.a.slug,"a"*64,load=load,lookup=lookup)
        self.assertEqual(read_registry(self.state),[])

    @unittest.skipUnless(shutil.which("sshd"),"OpenSSH unavailable")
    def test_real_candidate_proof_without_server_hostkey(self):
        # Dedicated config in disposable temp; no daemon/account mutation.
        path=self.state/"sshd_config";path.write_text(config([(self.a,"password")]))
        path.chmod(0o600)
        # Force a nonexistent dedicated hostkey and use a configured hostkey
        # line matching that path in the mocked fixed prefix only when absent.
        import site_sftp_mixed_sshd as adapter
        if adapter.HOST.exists():self.skipTest("dedicated hostkey exists")
        try:self.assertTrue(verify_candidate(path,self.new))
        except subprocess.CalledProcessError as error:
            diagnostic=error.stderr or ""
            unsupported=("PAMServiceName" in diagnostic or "PerSourcePenalties" in diagnostic) and ("Bad configuration" in diagnostic or "not allowed" in diagnostic)
            if unsupported and 'VERSION_ID="13"' not in Path("/etc/os-release").read_text():
                self.skipTest("older OpenSSH without dedicated PAM policy; Debian 13 CI remains mandatory")
            self.fail("candidate sshd validation failed: "+diagnostic[:500])
        self.assertEqual(list(self.state.glob(".syntax-*")),[])
