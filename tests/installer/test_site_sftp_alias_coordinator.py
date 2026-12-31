import sys,tempfile,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from test_site_sftp_alias_startup import OLD,NEW,H,HOST,G0,OWNER,RELEASE,JOB_ID,A,B
from site_sftp_alias_startup import read_names
from site_sftp_alias_coordinator import coordinator
from site_sftp_alias_store import Store
from site_sftp_alias_receipt import record
from site_sftp_mixed_store import read_registry,commit_registry
from site_hosting_transaction import require

class Fake:
    def __init__(self,fail=False,rollback_fail=False):
        self.active=G0;self.fail=fail;self.rollback_fail=rollback_fail
    def verify(self,g,h):
        require(g==self.active,"runtime fake divergente");return True
    def preflight(self,old,new):return True
    def switch(self,old,new,*args):
        self.active=new
        if self.fail:raise RuntimeError("falha sintética")
        return True
    def admin_unchanged(self):return True
    def restore(self,old,new,*args):
        if self.rollback_fail:raise RuntimeError("rollback sintético recusado")
        self.active=old;return True

class Coordinator(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name)
        commit_registry(self.state,[],OLD)
    def runco(self,runtime,**kw):
        opts=dict(owner=OWNER,release=RELEASE,host_names=HOST,select_short=A.slug,
                  prove_owner=lambda:True,password_read=lambda _:H)
        opts.update(kw)
        return coordinator(self.state,OLD,NEW,H,H,JOB_ID,runtime,**opts)
    def test_commit_and_pinned_name(self):
        r=Fake();self.assertEqual(self.runco(r),{"status":"done","changed":True})
        self.assertEqual(read_registry(self.state),NEW)
        saved=Store(self.state,lambda:True).read()
        self.assertIsNone(saved["pending"])
        self.assertEqual(read_names(saved["committed"]["names"],NEW)[A.slug][3],"alpha")
        self.assertEqual(read_names(saved["committed"]["names"],NEW)[B.slug][3],"beta")
        self.assertEqual(saved["committed"],r.active)
        self.assertEqual(json.loads((self.state/"transactions"/JOB_ID/"lifecycle.json").read_text())["status"],"done")
        proof=record(r.active,OWNER)
        self.assertNotIn("alpha",str(proof));self.assertNotIn(H[A.user],str(proof))
        self.assertNotEqual(record(G0,OWNER)["generation_sha256"],proof["generation_sha256"])
    def test_reverse_and_retain_source(self):
        r=Fake(fail=True)
        with self.assertRaisesRegex(RuntimeError,"anterior restaurada"):self.runco(r)
        self.assertEqual(read_registry(self.state),OLD)
        self.assertEqual(Store(self.state,lambda:True).read()["committed"],G0)
        self.assertEqual(r.active,G0)
        self.assertEqual(json.loads((self.state/"transactions"/JOB_ID/"lifecycle.json").read_text())["status"],"rolled_back")
    def test_uncertain_rollback_blocks_new_attempts(self):
        with self.assertRaisesRegex(RuntimeError,"revisão"):self.runco(Fake(fail=True,rollback_fail=True))
        self.assertIsNotNone(Store(self.state,lambda:True).read()["pending"])
        self.assertEqual(json.loads((self.state/"transactions"/JOB_ID/"lifecycle.json").read_text())["status"],"review")
        with self.assertRaises(RuntimeError):self.runco(Fake())
    def test_no_job_without_locks(self):
        with self.assertRaises(RuntimeError):self.runco(Fake(),prove_owner=lambda:False)
        self.assertFalse((self.state/"transactions"/JOB_ID).exists())
        self.assertEqual(read_registry(self.state),OLD)
