"""Read-only transient unit termination proof used before parent recovery."""
import sys,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import site_backup_active_launcher as l
from site_hosting_transaction import TransactionError

class Tests(unittest.TestCase):
    def test_loaded_inactive_or_collected_exact_unit(self):
        with tempfile.TemporaryDirectory() as d:
            cgroup=Path(d)/"child"
            for code,output in (
                (0,"LoadState=loaded\nActiveState=inactive\nMainPID=0\n"),
                (0,"LoadState=loaded\nActiveState=failed\nMainPID=0\n"),
                (1,"LoadState=not-found\nActiveState=inactive\n"),
                (0,"LoadState=not-found\nActiveState=inactive\nMainPID=0\n"),
            ):
                with self.subTest(output=output),patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],code,output,"")) as run:
                    self.assertTrue(l.child_stopped())
                    self.assertIn(l.NAME,run.call_args.args[0])
    def test_running_unknown_or_extra_cgroup_refused(self):
        with tempfile.TemporaryDirectory() as d:
            cgroup=Path(d)/"child"
            for code,output in (
                (0,"LoadState=loaded\nActiveState=active\nMainPID=42\n"),
                (0,"LoadState=loaded\nActiveState=inactive\nMainPID=42\n"),
                (0,"LoadState=loaded\nActiveState=inactive\n"),
                (1,"LoadState=not-found\nActiveState=inactive\nUnknown=x\n"),
                (1,"LoadState=not-found\n"),
            ):
                with self.subTest(output=output),patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],code,output,"")):
                    with self.assertRaises(TransactionError):l.child_stopped()
            cgroup.mkdir();(cgroup/"cgroup.procs").write_text("42\n")
            with patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],0,"LoadState=loaded\nActiveState=inactive\nMainPID=0\n","")):
                with self.assertRaises(TransactionError):l.child_stopped()
            with patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],1,"LoadState=not-found\nActiveState=inactive\n","")):
                with self.assertRaises(TransactionError):l.child_stopped()

class ReconcileTests(unittest.TestCase):
    def setUp(self):
        import os
        from site_backup_manifest import site_identity
        from site_specs import SiteSpec
        from site_backup_active_maintenance import record_for
        from site_hosting_transaction import journal
        from site_backup_transaction import plan,digest
        from contextlib import ExitStack,nullcontext
        from site_backup_inventory import inspected
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.history=root/"jobs";self.archives=root/"archives";self.stage=root/"stage"
        for p in (self.history,self.archives,self.stage):p.mkdir(mode=0o700)
        self.job="1"*8+"-"+"1"*4+"-"+"1"*4+"-"+"1"*4+"-"+"1"*12
        self.folder=self.history/self.job.replace("-","");self.folder.mkdir(mode=0o700)
        self.http_dir=self.folder/"http";self.http_dir.mkdir(mode=0o700)
        self.site=site_identity(SiteSpec("demo","demo.example.net"),1,2,1001,runtime="php")
        self.source={"site":self.site,"runtime":"original"}
        self.services={"protected":"active"}
        self.expected=plan({"site":self.site,"release":"a"*64,"services":digest(self.services),
                            "source":digest(self.source),"key_id":"b"*64,"destination":"c"*64,
                            "admitted_bytes":1<<20,"dedicated_cipher_uid":1002})
        self.tx={"version":1,"job":self.folder.name,"phase":"review","plan":self.expected}
        self.tx_path=self.folder/"transaction.json";journal(self.tx_path,self.tx,initial=True)
        nginx=root/"nginx";fpm=root/"fpm";link=root/"enabled"
        nginx.write_bytes(b"original nginx");fpm.write_bytes(b"original fpm");link.symlink_to(nginx)
        self.http={"slug":"demo","files":{nginx:nginx.read_bytes(),fpm:fpm.read_bytes()},
                   "nginx":nginx,"link":link,"maintenance":b"temporary maintenance"}
        for filename,data in (("nginx.conf",nginx.read_bytes()),("fpm.conf",fpm.read_bytes()),("maintenance.conf",self.http["maintenance"])):
            path=self.http_dir/filename;path.write_bytes(data);path.chmod(0o600)
        for filename,status in (("deactivation.json","review"),("recovery.json","review"),("recovery-parent.json","done")):
            journal(self.http_dir/filename,record_for(self.http,self.http["maintenance"],status),initial=True)
        self.row={"job":self.job,"phase":"recovered","request":{"action":"backup-active-apply","slug":"demo",
                  "fingerprint":"e"*64,"admitted_bytes":1<<20,"approval":digest(self.expected),"snapshot":True,"downtime":True}}
        stack=ExitStack();self.addCleanup(stack.close)
        stack.enter_context(patch.multiple(l,HISTORY=self.history,ARCHIVES=self.archives,STAGE=self.stage,
              prove=lambda _:True,child_stopped=lambda **_:True,receipts=lambda:[self.row],
              exact_folder=lambda p,m: (p.stat().st_dev,p.stat().st_ino),source_material=lambda *a,**k:(self.source,self.http),
              private_storage=lambda:"c"*64,service_proof=lambda:self.services,published_runtime_health=lambda *_:True,
              inspected=lambda identity,history,archives,**kw:inspected(identity,history,archives,owner=os.geteuid(),**kw),
              certbot_locks=lambda:nullcontext(),collect_locks=lambda:{},recovery_locked=lambda j,fn:fn({})))
    def test_plan_no_write_exact_apply_preserves_original_review(self):
        from site_hosting_tls_transaction import read_record
        result=l.reconcile_pre_capture(self.job,"demo.example.net")
        self.assertEqual(read_record(self.tx_path),self.tx)
        self.assertFalse((self.folder/"reconciliation.json").exists())
        with self.assertRaises(TransactionError):l.reconcile_pre_capture(self.job,"demo.example.net","f"*64)
        done=l.reconcile_pre_capture(self.job,"demo.example.net",result["approval"])
        self.assertEqual(done["status"],"rolled_back")
        self.assertEqual(read_record(self.tx_path)["phase"],"rolled_back")
        self.assertEqual(read_record(self.folder/"reconciliation.json")["original"],self.tx)
        with self.assertRaises(TransactionError):l.reconcile_pre_capture(self.job,"demo.example.net")
    def test_unknown_evidence_or_wrong_domain_rejected(self):
        from site_hosting_transaction import journal
        from site_backup_active_maintenance import record_for
        for domain in ("other.example.net","demo.example.net"):
            if domain=="demo.example.net":
                p=self.folder/"candidate.enc";p.write_bytes(b"x")
            with self.assertRaises(TransactionError):l.reconcile_pre_capture(self.job,domain)
        p.unlink()
        p=self.archives/("a"*64+".enc");p.write_bytes(b"unknown")
        with self.assertRaises(TransactionError):l.reconcile_pre_capture(self.job,"demo.example.net")
        p.unlink()
        p=self.stage/self.folder.name;p.mkdir()
        with self.assertRaises(TransactionError):l.reconcile_pre_capture(self.job,"demo.example.net")
        p.rmdir()
        journal(self.http_dir/"recovery-parent.json",record_for(self.http,self.http["maintenance"],"review"))
        with self.assertRaises(TransactionError):l.reconcile_pre_capture(self.job,"demo.example.net")
        self.assertFalse((self.folder/"reconciliation.json").exists())
if __name__=="__main__":unittest.main()
