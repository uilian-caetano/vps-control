import base64,struct,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_mixed_inventory import change,projection
from site_sftp_mixed_store import commit_registry,read_registry
from site_sftp_auth_policy import PAM_SERVICE,pam_config
from site_sftp_files import replace as real_replace
import site_sftp_mixed_files as files


def key(byte):
    return "ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+byte*32).decode()

class MixedFilesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name);self.config=root/"config";self.units=root/"units";self.pam=root/"pam";self.history=root/"history";self.registry=root/"registry"
        for folder in (self.units,self.pam):folder.mkdir(mode=0o755);folder.chmod(0o755)
        for folder in (self.history,self.registry):folder.mkdir(mode=0o700)
        self.admin=self.pam/"sshd";self.admin.write_text("admin SSH unchanged")
        self.a=SiteSpec("alpha","alpha.example.net");self.b=SiteSpec("bravo","bravo.example.net")
        self.hash="$2y$12$"+"A"*53;self.hash2="$2y$12$"+"B"*53
        self.old=change(change([],self.a,1001,1001,"key",key(b"a")),self.b,1002,1002,"key",key(b"b"))
        self.new=change(self.old,self.b,1002,1002,"password",self.hash)
        self.hashes={self.b.user:self.hash}
        self.apply([],self.old,{},{},"initial")
        self.policy=self.pam/PAM_SERVICE;self.policy.write_text(pam_config());self.policy.chmod(0o644)
    def apply(self,old,new,old_hashes,new_hashes,name,hook=lambda *_:True,stopped=lambda:True):
        return files.apply(old,new,old_hashes,new_hashes,self.history/name,
                           config=self.config,units=self.units,pam=self.pam,
                           stopped=stopped,verify_candidate=hook)
    def verify(self,records,hashes):
        return files.verify_actual(self.config,self.units,self.pam,records,hashes)
    def test_switch_password_and_back_to_key_preserves_admin(self):
        def checked(candidate,records):
            self.assertEqual(records,self.new)
            self.assertNotIn(self.hash,candidate.read_text())
            self.assertIn("Match User "+self.b.user,candidate.read_text());return True
        self.assertTrue(self.apply(self.old,self.new,{},self.hashes,"password",checked))
        self.assertTrue(self.verify(self.new,self.hashes))
        self.assertEqual((self.config/"passwords").stat().st_mode&0o777,0o600)
        self.assertTrue((self.pam/PAM_SERVICE).exists())
        self.assertFalse((self.config/"keys"/self.b.user).exists())
        self.assertEqual(self.admin.read_text(),"admin SSH unchanged")
        for path in (self.history/"password").iterdir():
            self.assertNotIn(self.hash.encode(),path.read_bytes())
        self.assertTrue(self.apply(self.new,self.old,self.hashes,{},"key-again"))
        self.assertTrue(self.verify(self.old,{}));self.assertFalse((self.config/"passwords").exists())
        self.assertEqual((self.pam/PAM_SERVICE).read_text(),pam_config())
        self.assertEqual(self.admin.read_text(),"admin SSH unchanged")
    def test_rollback_no_hash_history(self):
        tripped=False
        def fail_once(path,old,new):
            nonlocal tripped
            if path==self.config/"passwords" and not tripped:
                tripped=True;raise RuntimeError("synthetic write failure")
            return real_replace(path,old,new)
        with patch.object(files,"replace",side_effect=fail_once):
            with self.assertRaises(RuntimeError):self.apply(self.old,self.new,{},self.hashes,"failure")
        self.assertTrue(self.verify(self.old,{}))
        self.assertEqual(json.loads((self.history/"failure"/"transaction.json").read_text())["status"],"rolled_back")
        self.assertFalse((self.config/"passwords").exists())
    def test_refuse_unknown_pam_or_unstopped_daemon(self):
        path=self.pam/PAM_SERVICE;path.write_text("external")
        with self.assertRaises(RuntimeError):self.apply(self.old,self.new,{},self.hashes,"collision")
        self.assertEqual(path.read_text(),"external");path.write_text(pam_config());path.chmod(0o644)
        with self.assertRaises(RuntimeError):self.apply(self.old,self.new,{},self.hashes,"running",stopped=lambda:False)
        self.assertTrue(self.verify(self.old,{}))
    def test_refuse_interrupted_temp_even_without_password_record(self):
        (self.config/".sftp-orphan").write_text("synthetic")
        with self.assertRaises(RuntimeError):self.verify(self.old,{})
    def test_versioned_registry_CAS_no_bcrypt(self):
        commit_registry(self.registry,[],self.old)
        self.assertEqual(json.loads((self.registry/"registry.json").read_text())["version"],1)
        commit_registry(self.registry,self.old,self.new)
        self.assertEqual(read_registry(self.registry),self.new)
        raw=(self.registry/"registry.json").read_text()
        self.assertNotIn(self.hash,raw);self.assertEqual(json.loads(raw)["version"],2)
        with self.assertRaises(RuntimeError):commit_registry(self.registry,self.old,[])
        commit_registry(self.registry,self.new,self.old)
        self.assertEqual(json.loads((self.registry/"registry.json").read_text())["version"],1)

    def test_missing_pam_prerequisite_refuses_without_worker_writes(self):
        self.policy.unlink()
        with self.assertRaises((OSError,RuntimeError)):
            self.apply(self.old,self.new,{},self.hashes,"no-pam")
        self.assertFalse(self.policy.exists())
        self.assertTrue(self.verify(self.old,{}))

    def test_isolated_unit_switch_with_exact_reverse(self):
        from site_sftp_alias_unit import COMMAND
        from site_sftp_files import manifest
        unit=self.units/"vps-control-sftp.service"
        config=self.config/"sshd_config"
        original=unit.read_bytes();canonical=config.read_bytes()
        self.assertTrue(files.apply(self.old,self.old,{},{},self.history/"alias",
                                    config=self.config,units=self.units,pam=self.pam,
                                    stopped=lambda:True,verify_candidate=lambda *_:True,new_alias=True))
        self.assertTrue(files.verify_actual(self.config,self.units,self.pam,self.old,{},alias=True))
        self.assertEqual(config.read_bytes(),canonical)
        self.assertIn(("ExecStart="+COMMAND+"\n").encode(),unit.read_bytes())
        self.assertNotIn(b"ExecReload=",unit.read_bytes())
        with self.assertRaises(RuntimeError):self.verify(self.old,{})
        stage=json.loads((self.history/"alias"/"transaction.json").read_text())
        self.assertEqual(stage,{"status":"staged","old":manifest(projection(self.old,{})),
                                "new":manifest(projection(self.old,{},alias=True))})
        self.assertTrue(files.apply(self.old,self.old,{},{},self.history/"reverse",
                                    config=self.config,units=self.units,pam=self.pam,
                                    stopped=lambda:True,verify_candidate=lambda *_:True,old_alias=True))
        self.assertEqual(unit.read_bytes(),original)
        self.assertTrue(self.verify(self.old,{}))
        self.assertEqual(self.admin.read_text(),"admin SSH unchanged")
