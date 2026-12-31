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
        from site_backup_manifest import site_identity,SiteSpec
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
        self.site=site_identity(SiteSpec("demo","demo.example.net"),1,1796083200,1001,runtime="php")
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
              prove_review=lambda _:True,review_scope=lambda *_:True,child_stopped=lambda **_:True,receipts=lambda:[self.row],
              exact_folder=lambda p,m: (p.stat().st_dev,p.stat().st_ino),source_material=lambda *a,**k:(self.source,self.http),
              private_storage=lambda:"c"*64,service_proof=lambda:self.services,published_runtime_health=lambda *_:True,
              inspected=lambda identity,history,archives,**kw:inspected(identity,history,archives,owner=os.geteuid(),**kw),
              certbot_locks=lambda:nullcontext(),collect_review=lambda:{},recovery_locked=lambda j,fn:fn({})))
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


class ReviewScopeTests(unittest.TestCase):
    def test_plan_write_mounts_and_apply_exact_job_only(self):
        job="a4a39913-5ffa-47e7-936e-dc1577b9b14f";domain="demo.example.net"
        base="1 0 0:1 / / ro - overlay overlay ro\n"
        def line(n,path):
            return f"{n} 1 0:2 / {path} rw - ext4 disk rw\n"
        plan_mounts=base+"".join(line(n,p) for n,p in enumerate(l.REVIEW_PATHS,2))
        self.assertTrue(l.review_mount_scope(plan_mounts,job,False))
        paths=l.review_paths(job,True);selected=paths[-1]
        self.assertTrue(l.review_mount_scope(plan_mounts+line(8,selected),job,True))
        for raw,applying in ((plan_mounts+line(8,selected),False),
                           (plan_mounts,True),(plan_mounts+line(8,"/srv/vps-control/sites"),False),
                           (plan_mounts+line(8,"/etc/nginx"),False)):
            with self.assertRaises(TransactionError):l.review_mount_scope(raw,job,applying)
        dry=l.review_arguments("plan",job,domain,None);apply=l.review_arguments("apply",job,domain,"a"*64)
        self.assertNotIn(selected," ".join(dry));self.assertIn(selected," ".join(apply))
        self.assertIn("--unit="+l.REVIEW_NAME,dry)
        self.assertEqual(dry[-7:],["/usr/bin/python3","-I","-B",l.REVIEW_ENTRY,"--worker","plan",job,domain][-7:])
        self.assertFalse(any("CAP_NET_BIND_SERVICE" in a for a in dry))
        for operation,badjob,baddomain,token in (("apply",job,domain,None),("plan","../x",domain,None),
                                                ("plan",job,"invalid/path",None),("plan",job,domain,"a"*64)):
            with self.assertRaises((TransactionError,ValueError)):l.review_arguments(operation,badjob,baddomain,token)
if __name__=="__main__":unittest.main()
