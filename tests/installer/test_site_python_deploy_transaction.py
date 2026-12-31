import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_python_deploy_transaction import apply,approval_digest
from site_python_code_swap import digest

OLD={'main.py':'b'*64,'uploaded_app':None};NEW={'main.py':'c'*64,'uploaded_app':'d'*64}
PLAN={'slug':'sample','site_fingerprint':'a'*64,'job':'a'*32,'previous':digest(OLD),'candidate':digest(NEW),'previous_parts':OLD,'candidate_parts':NEW}
PLAN['approval']=approval_digest(PLAN)

class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name);self.path.chmod(0o700)
        self.runtime=Mock()
        for name in ('preflight','stop','switch','start','verify','restore'):
            getattr(self.runtime,name).return_value=True
    def status(self):
        return json.loads((self.path/(PLAN['job']+'.json')).read_text())['status']
    def test_exact_success_and_replay_refused(self):
        self.assertEqual(apply(PLAN,self.path,self.runtime,confirm=True),{'status':'done','code':PLAN['candidate']})
        self.assertEqual(self.status(),'done');self.runtime.verify.assert_called_once_with(PLAN,PLAN['candidate'])
        self.runtime.restore.assert_not_called()
        with self.assertRaises(RuntimeError):apply(PLAN,self.path,self.runtime,confirm=True)
        self.runtime.switch.assert_called_once()
    def test_failed_candidate_restores_verified_previous(self):
        self.runtime.verify.side_effect=[False,True]
        with self.assertRaises(RuntimeError):apply(PLAN,self.path,self.runtime,confirm=True)
        self.assertEqual(self.status(),'rolled_back');self.runtime.restore.assert_called_once_with(PLAN)
        self.assertEqual(self.runtime.verify.call_args.args,(PLAN,PLAN['previous']))
    def test_partial_switch_failure_and_unverified_rollback(self):
        self.runtime.switch.return_value=False;self.runtime.restore.return_value=False
        with self.assertRaises(RuntimeError):apply(PLAN,self.path,self.runtime,confirm=True)
        self.assertEqual(self.status(),'review');self.runtime.start.assert_not_called()
        with self.assertRaises(RuntimeError):apply(PLAN,self.path,self.runtime,confirm=True)
    def test_no_mutation_without_fresh_preflight_or_confirmation(self):
        with self.assertRaises(RuntimeError):apply(PLAN,self.path,self.runtime)
        self.runtime.preflight.return_value=False
        with self.assertRaises(RuntimeError):apply(PLAN,self.path,self.runtime,confirm=True)
        self.assertEqual(list(self.path.iterdir()),[]);self.runtime.stop.assert_not_called()
        with self.assertRaises(ValueError):apply(PLAN|{'slug':'../bad'},self.path,self.runtime,confirm=True)
