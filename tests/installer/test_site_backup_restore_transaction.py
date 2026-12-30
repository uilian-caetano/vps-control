import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import unittest
from copy import deepcopy
from site_backup_restore_transaction import plan,apply,digest
from site_hosting_transaction import TransactionError
VALUE={'site':{'slug':'demo','domain':'demo.test','site_id':1,'created_at':100,'uid':1000,'runtime':'php'},
       **{k:'a'*64 for k in ('archive_id','manifest_sha256','fingerprint','release','protected')},
       'scopes':{'data':{'original':[4,10],'candidate':[4,11]},'public':{'original':[4,12],'candidate':[4,13]}}}
class Runtime:
    def __init__(self,fail=False,ambiguous=False):self.value=deepcopy(VALUE);self.state=deepcopy(VALUE['scopes']);self.records=[];self.calls=[];self.fail=fail;self.ambiguous=ambiguous
    def preflight(self):return self.value
    def observe(self):return deepcopy(self.state)
    def inactive(self,_):return True
    def protected(self,_):return True
    def record(self,row,initial):self.records.append(deepcopy(row))
    def exchange(self,name,expected):
        assert self.state[name]==expected
        self.calls.append(name);self.state[name]={'original':expected['candidate'],'candidate':expected['original']}
        return not self.ambiguous
    def verify_restored(self,_):return not self.fail
    def preserve_original(self,expected,after):return self.state==after
class Tests(unittest.TestCase):
    def runjob(self,rt):return apply(rt,'b'*32,digest(plan(VALUE)),confirmed=True,snapshot=True)
    def test_scopes_and_same_filesystem(self):
        for mutate in (lambda v:v['scopes'].pop('public'),lambda v:v['scopes']['public'].update(candidate=[5,3]),lambda v:v['scopes']['public'].update(candidate=[4,11])):
            v=deepcopy(VALUE);mutate(v)
            with self.assertRaises(TransactionError):plan(v)
    def test_public_only_contract(self):
        v=deepcopy(VALUE);v["scopes"].pop("data");self.assertEqual(plan(v),v)
    def test_success_preserves_original_inodes(self):
        rt=Runtime();self.assertTrue(self.runjob(rt)['originals_preserved'])
        self.assertEqual(rt.records[-1]['phase'],'done')
        for scope,row in rt.state.items():self.assertEqual(row['candidate'],VALUE['scopes'][scope]['original'])
    def test_exact_approval_and_rollback(self):
        rt=Runtime()
        with self.assertRaises(TransactionError):apply(rt,'b'*32,'0'*64,confirmed=True,snapshot=True)
        self.assertFalse(rt.calls)
        rt=Runtime(fail=True)
        with self.assertRaises(RuntimeError):self.runjob(rt)
        self.assertEqual(rt.calls,['data','public','public','data']);self.assertEqual(rt.state,VALUE['scopes'])
        self.assertEqual(rt.records[-1]['phase'],'rolled_back')
    def test_ambiguous_exchange_never_replays(self):
        rt=Runtime(ambiguous=True)
        with self.assertRaises(RuntimeError):self.runjob(rt)
        self.assertEqual(rt.calls,['data']);self.assertEqual(rt.records[-1]['phase'],'review')
