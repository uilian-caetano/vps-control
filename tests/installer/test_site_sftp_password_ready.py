import hashlib,json,os,stat,sys,tempfile,unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from release_compatibility import compatible_pair
from panel_release import tree
from site_sftp_password_ready import check,smoke_report,FLAGS,publish_empty_ready

REPORT="12345678-1234-1234-1234-123456789012"

class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.root.chmod(0o700)
    def write(self,path,value):
        path.write_text(json.dumps(value));path.chmod(0o600)
    def test_two_exact_code_revisions_or_no_gate(self):
        app=self.root/"app";app.mkdir(mode=0o755);(app/"BUILD").write_text("000196\n");(app/"code").write_text("current")
        history=self.root/"history";history.mkdir(mode=0o700)
        previous=history/"prior";previous.mkdir(mode=0o700);saved=previous/"app";saved.mkdir(mode=0o755)
        (saved/"BUILD").write_text("000195\n");(saved/"code").write_text("old")
        release={"app":tree(app),"units":{}};self.write(self.root/"release.json",release)
        self.write(previous/"previous.json",{"app":tree(saved),"units":{}})
        self.write(history/"rollback.json",{"current":release,"backup":"prior"})
        args={"app":app,"history":history,"manifest":self.root/"release.json"}
        self.assertEqual(compatible_pair(195,**args),{"active":196,"rollback":195})
        with self.assertRaises(RuntimeError):compatible_pair(196,**args)
        (saved/"code").write_text("drift")
        with self.assertRaises(RuntimeError):compatible_pair(195,**args)
    @patch("site_sftp_password_ready.prerequisites",return_value={"active":196,"rollback":195})
    def test_approval_requires_exact_actual_report(self,proof):
        reports=self.root/"reports";reports.mkdir(mode=0o700);folder=reports/REPORT;folder.mkdir(mode=0o700)
        report={"version":1,"status":"done","build":"000196","flags":{flag:True for flag in FLAGS}}
        path=folder/"report.json";self.write(path,report)
        ready=self.root/"ready.json"
        self.assertFalse(check(path=ready,reports=reports));proof.assert_not_called()
        self.write(ready,{"version":1,"report":REPORT,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"build":"000196"})
        self.assertTrue(check(path=ready,reports=reports));proof.assert_called_once()
        report["flags"]["switch"]=False;self.write(path,report)
        with self.assertRaises(RuntimeError):check(path=ready,reports=reports)
        report["flags"]["switch"]=True;report["build"]="000197";self.write(path,report)
        with self.assertRaises(RuntimeError):check(path=ready,reports=reports)

    @unittest.skipUnless(os.geteuid()==0,"root no container Debian")
    def test_root_metadata_is_readable_but_contains_no_secret_and_no_overwrite_of_accounts(self):
        folder=self.root/"agent-state";folder.mkdir(mode=0o750);folder.chmod(0o750)
        path=folder/"registry.json"
        with patch("site_sftp_password_ready.pwd.getpwnam",return_value=SimpleNamespace(pw_gid=os.getegid())):
            self.assertTrue(publish_empty_ready(path))
            self.assertEqual(json.loads(path.read_text()),{"status":"ready","password_ready":True,"records":[]})
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o640)
            self.assertEqual(path.stat().st_gid,os.getegid())
            self.assertTrue(publish_empty_ready(path))
            path.write_text(json.dumps({"status":"ready","records":[{"slug":"existing"}]}))
            with self.assertRaises(RuntimeError):publish_empty_ready(path)
            self.assertEqual(json.loads(path.read_text())["records"],[{"slug":"existing"}])
