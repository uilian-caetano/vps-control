import sys,unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_active_restore_transaction import plan,restore,digest
from site_hosting_transaction import TransactionError

SCOPES={"public":{"original":[4,10],"candidate":[4,11]},"data":{"original":[4,12],"candidate":[4,13]}}
VALUE={"restore":{"site":{"slug":"demo","domain":"demo.test","site_id":1,"created_at":100,"uid":1000,"runtime":"php"},
    **{k:"a"*64 for k in ("archive_id","manifest_sha256","fingerprint","release","protected")},"scopes":SCOPES},"publication":"c"*64}
class Runtime:
    def __init__(self,fail=None):
        self.fail=fail;self.state=deepcopy(SCOPES);self.pausing=False;self.inner=[];self.outer=[];self.calls=[]
    def preflight(self):return deepcopy(VALUE)
    def active_original(self,e):return not self.pausing and self.state==SCOPES
    def record(self,row,initial):self.outer.append(deepcopy(row))
    def pause(self,e):self.calls.append("pause");self.pausing=True;return self.fail!="pause"
    def paused(self,e):return self.pausing
    def swap_adapter(self,e):
        parent=self
        class Adapter:
            def preflight(self):return deepcopy(VALUE["restore"])
            def observe(self):return deepcopy(parent.state)
            def inactive(self,e):return parent.pausing
            def protected(self,e):return True
            def record(self,row,initial):parent.inner.append(deepcopy(row))
            def exchange(self,name,expected):
                assert parent.pausing and parent.state[name]==expected
                parent.calls.append(name);parent.state[name]={"original":expected["candidate"],"candidate":expected["original"]}
                return parent.fail!="ambiguous"
            def verify_restored(self,e):return parent.fail!="verify"
            def preserve_original(self,e,after):return parent.state==after
        return Adapter()
    def resume_restored(self,e):
        self.calls.append("resume-restored")
        if self.fail=="resume-closed":return False
        self.pausing=False
        return self.fail!="resume-unknown"
    def active_restored(self,e,after):return not self.pausing and self.state==after
    def inner_rolled_back(self,e):return bool(self.inner) and self.inner[-1]["phase"]=="rolled_back"
    def original_scopes(self,e,before):return self.state==before
    def restored_scopes(self,e,after):return self.state==after
    def reverse_restored(self,e,after,before):
        assert self.pausing and self.state==after
        self.calls.append("reverse");self.state=deepcopy(before);return True
    def resume_original(self,e):self.calls.append("resume-original");self.pausing=False;return self.state==SCOPES

class Tests(unittest.TestCase):
    def job(self,rt,**kw):
        return restore(rt,"b"*32,digest(plan(VALUE)),confirmed=True,snapshot=True,downtime=True,**kw)
    def test_success(self):
        rt=Runtime();self.assertTrue(self.job(rt)["originals_preserved"]);self.assertEqual(rt.outer[-1]["phase"],"done")
        self.assertEqual(rt.calls,["pause","data","public","resume-restored"])
    def test_pause_failure_preserves_original(self):
        rt=Runtime("pause")
        with self.assertRaises(RuntimeError):self.job(rt)
        self.assertEqual(rt.calls,["pause","resume-original"]);self.assertEqual(rt.outer[-1]["phase"],"rolled_back")
    def test_failed_verify_rollback(self):
        rt=Runtime("verify")
        with self.assertRaises(RuntimeError):self.job(rt)
        self.assertEqual(rt.calls,["pause","data","public","public","data","resume-original"]);self.assertEqual(rt.state,SCOPES)
    def test_ambiguous_swap_never_resume(self):
        rt=Runtime("ambiguous")
        with self.assertRaises(RuntimeError):self.job(rt)
        self.assertEqual(rt.calls,["pause","data"]);self.assertEqual(rt.outer[-1]["phase"],"review")
    def test_failed_resume_only_reverse_if_still_paused(self):
        rt=Runtime("resume-closed")
        with self.assertRaises(RuntimeError):self.job(rt)
        self.assertEqual(rt.calls,["pause","data","public","resume-restored","reverse","resume-original"])
        self.assertEqual(rt.state,SCOPES);self.assertEqual(rt.outer[-1]["phase"],"rolled_back")
        rt=Runtime("resume-unknown")
        with self.assertRaises(RuntimeError):self.job(rt)
        self.assertEqual(rt.calls,["pause","data","public","resume-restored"]);self.assertEqual(rt.outer[-1]["phase"],"review")
    def test_approval(self):
        rt=Runtime()
        with self.assertRaises(TransactionError):restore(rt,"b"*32,"0"*64,confirmed=True,snapshot=True,downtime=True)
        self.assertFalse(rt.calls)

    def test_concrete_adapter_preflight_returns_raw_plan(self):
        from unittest.mock import Mock
        from site_backup_active_restore_scope import Active
        swap=Mock();swap.preflight.return_value=VALUE["restore"]
        active=Active(VALUE,"b"*32,Path("/reserved/fixture"),swap,{"maintenance":b"fixture"},
                      boundary=lambda:True,syntax=lambda:None,reload_services=lambda:None,wait_idle=lambda:True,
                      prove_active=lambda:True,prove_paused=lambda:True)
        self.assertEqual(plan(active.preflight()),plan(VALUE))
