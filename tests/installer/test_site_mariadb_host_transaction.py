import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_host_transaction import candidate,digest,activate
from site_hosting_transaction import TransactionError

SCHEMAS=['information_schema','mysql','performance_schema','sys']
ACCOUNTS=[('root','localhost'),('mysql','localhost'),('mariadb.sys','localhost')]
JOB='a'*32

class Runtime:
    def __init__(self,fail=None):
        self.fail=fail;self.calls=[];self.marker=None;self.config=False;self.started=False
    def preflight(self):
        return {'release':'a'*64,'total':2048,'available':1500,'pressure':0.0,'hosting_reserved':256,
                'redis_sites':1,'fresh':True,'protected':'b'*64}
    def record(self,record,initial):
        self.calls.append(record['phase'])
    def prepare(self,c,u):self.config=True;return self.fail!='config'
    def start_configured(self):self.started=True;return self.fail!='start'
    def host_proof(self):return self.fail!='host'
    def objects(self):return SCHEMAS+(['unknown'] if self.fail=='objects' else []),ACCOUNTS
    def protected(self,value):return value=='b'*64
    def commit(self,marker):self.marker=marker;return self.fail!='commit'
    def reservation(self):return 0 if self.fail=='reservation' else 414
    def stop_and_mask(self):self.started=False;return self.fail!='rollback'
    def remove_exact_candidate(self,c,u,marker):self.config=False;self.marker=None;return True
    def clean(self):return not(self.config or self.started or self.marker)

class Tests(unittest.TestCase):
    def run_tx(self,rt):return activate(rt,JOB,digest(candidate(rt.preflight())),confirmed=True,snapshot=True)
    def test_lite_and_review_fail_closed(self):
        state=Runtime().preflight()
        for bad in ({'total':963,'available':800},{'fresh':False},{'pressure':30}):
            with self.assertRaises((TransactionError,ValueError)):candidate({**state,**bad})
        rt=Runtime()
        with self.assertRaises(TransactionError):activate(rt,JOB,'a'*64,confirmed=True,snapshot=True)
        self.assertEqual(rt.calls,[])
    def test_success(self):
        rt=Runtime();self.assertEqual(self.run_tx(rt)['status'],'active')
        self.assertEqual(rt.calls,['preparing','configuring','starting','proving','committing','done'])
    def test_partial_failure_rolls_back_only_candidate(self):
        for stage in ('config','start','host','objects','commit','reservation'):
            rt=Runtime(stage)
            with self.assertRaises(RuntimeError):self.run_tx(rt)
            self.assertTrue(rt.clean());self.assertEqual(rt.calls[-1],'rolled_back')
    def test_rollback_failure_marks_review(self):
        rt=Runtime('rollback');rt.host_proof=lambda:False
        with self.assertRaises(RuntimeError):self.run_tx(rt)
        self.assertEqual(rt.calls[-1],'review')
if __name__=='__main__':unittest.main()
