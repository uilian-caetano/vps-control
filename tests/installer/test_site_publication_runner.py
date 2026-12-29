from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_runner import step,SafeStageFailure,rollback_record
from site_publication_journal import start_record,end_record
from site_publication_plan import PublicationTarget,STAGES
from site_specs import SiteSpec
A="12345678-1234-1234-1234-123456789012"
B="12345678-1234-1234-1234-123456789013"

class Store:
    def __init__(self,t):self.t=t;self.value=None
    def read(self):return self.value
    def begin(self,stage,job,verified_retry=False):
        self.value=start_record(self.t,stage,job,self.value,verified_retry=verified_retry)
    def end(self,job,stage,**kw):
        self.value=end_record(self.t,self.value,job,stage,**kw);return self.value

class RunnerTests(unittest.TestCase):
    def setUp(self):
        site=SiteSpec("sample","sample.example.net")
        self.t=PublicationTarget(1,100,site,(site.domain,));self.observed="reserve";self.calls=[];self.store=Store(self.t)
    def action(self,target,stage,**kw):
        self.calls.append(stage);self.observed=STAGES[STAGES.index(stage)+1]
    def run_step(self,job=A,retry=False,action=None):
        return step("sample",self.t.fingerprint,job,retry=retry,inspector=lambda _: (self.t,self.observed),
                    journal_factory=lambda _:self.store,action=action or self.action)
    def test_one_stage_per_run(self):
        for index,expected in enumerate(("dns","http","ssl","complete")):
            value=self.run_step();self.assertEqual(value["stage"],expected);self.assertEqual(len(self.calls),index+1)
        self.assertEqual(value["status"],"done");self.assertEqual(self.run_step()["status"],"done")
    def test_dns_preexisting_skips_remote_write(self):
        self.run_step();self.observed="http"
        self.assertEqual(self.run_step()["stage"],"http");self.assertEqual(self.calls,["reserve"])
    def test_confirmed_dns_lag_can_retry_but_uncertain_cannot(self):
        self.run_step()
        lag=self.run_step(action=lambda *a,**k:None);self.assertEqual(lag["status"],"failed")
        self.observed="http"
        self.assertEqual(self.run_step(B,retry=True)["stage"],"http")
        def fail(*a,**k):raise RuntimeError("unknown side effects")
        self.assertEqual(self.run_step(B,action=fail)["status"],"review")
        with self.assertRaises(RuntimeError): self.run_step(B,retry=True)
    def test_preflight_failure_is_retryable(self):
        self.run_step()
        def fail(*a,**k):raise SafeStageFailure("read-only DNS denied")
        value=self.run_step(action=fail)
        self.assertEqual((value["status"],value["stage"]),("failed","dns"))
        self.assertEqual(self.run_step(B,retry=True)["stage"],"http")

    def test_rollback_record_is_exact_candidate(self):
        from site_hosting_plan import plan
        answers={self.t.site.domain:{"domain":self.t.site.domain,"A":{"status":"resolvido","addresses":["8.8.8.8"]},"AAAA":{"status":"sem_registro","addresses":[]}}}
        record=rollback_record(plan(self.t.site,list(self.t.names),{"8.8.8.8"},answers,set()))
        self.assertEqual(record["status"],"rolled_back")
        self.assertEqual(record["domains"],list(self.t.names))
        self.assertEqual(len(record["files"]),2)
        self.assertTrue(all(len(value)==64 for value in record["files"].values()))

    def test_fingerprint_refusal_and_interruption(self):
        with self.assertRaises(RuntimeError):step("sample","0"*64,A,inspector=lambda _: (self.t,self.observed),journal_factory=lambda _:self.store,action=self.action)
        self.store.begin("reserve",A)
        with self.assertRaises(RuntimeError):self.run_step()
        self.assertEqual(self.calls,[])
