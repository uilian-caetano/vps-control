import json,os,sys,tempfile,unittest,subprocess
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_firewall_inventory import TABLE,expected_match
from site_firewall_ownership import inspect,absent,owned,value_for,commit,snapshot,restore_marker,bound_plan
from site_hosting_transaction import TransactionError,journal
BOOT='11111111-2222-3333-4444-555555555555'
PROTECTED=['8.8.8.8']
def fixture(elements=('1.1.1.1',),handle=1):
    rows=[{'metainfo':{'json_schema_version':1}},
          {'table':{'family':'inet','name':TABLE,'handle':handle}},
          {'set':{'family':'inet','table':TABLE,'name':'blocked4','type':'ipv4_addr','elem':list(elements),'handle':2}},
          {'set':{'family':'inet','table':TABLE,'name':'blocked6','type':'ipv6_addr','handle':3}},
          {'chain':{'family':'inet','table':TABLE,'name':'input','type':'filter','hook':'input','prio':-5,'policy':'accept','handle':4}}]
    for i,(protocol,name) in enumerate((('ip','blocked4'),('ip6','blocked6')),5):
        rows.append({'rule':{'family':'inet','table':TABLE,'chain':'input','handle':i,
                 'expr':[expected_match(protocol,'saddr','@'+name),expected_match('tcp','dport',{'set':[80,443]}),
                         {'counter':{'packets':3,'bytes':300}},{'drop':None}]}})
    return json.dumps({'nftables':rows})
class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'owned.json'
    def test_stable_identity_and_foreign_recreation(self):
        a=inspect(fixture(),PROTECTED,BOOT,123)
        b=inspect(fixture(('1.1.1.1','9.9.9.9')),PROTECTED,BOOT,123)
        self.assertEqual(a['identity'],b['identity'])
        self.assertNotEqual(a['identity'],inspect(fixture(handle=9),PROTECTED,BOOT,123)['identity'])
        self.assertNotEqual(a['identity'],inspect(fixture(),PROTECTED,'11111111-2222-3333-4444-555555555556',123)['identity'])
        self.assertNotEqual(a['identity'],inspect(fixture(),PROTECTED,BOOT,124)['identity'])
        self.assertTrue(owned(self.path,absent()))
        self.assertFalse(owned(self.path,a))
        journal(self.path,value_for(a),initial=True)
        self.assertTrue(owned(self.path,a))
        self.assertFalse(owned(self.path,b));self.assertFalse(owned(self.path,absent()))
        self.assertFalse(owned(self.path,inspect(fixture(handle=9),PROTECTED,BOOT,123)))
    def test_commit_needs_root_and_positive_operation(self):
        a=inspect(fixture(),PROTECTED,BOOT,123)
        with self.assertRaises(TransactionError):commit(self.path,absent(),a)
        if os.geteuid()!=0:
            with self.assertRaises(TransactionError):commit(self.path,absent(),a,applied_exactly=True)
        self.assertFalse(self.path.exists())
    def test_snapshot_no_foreign_rule_reads_or_mutation(self):
        listing=json.dumps({"nftables":[{"metainfo":{"json_schema_version":1}},{"table":{"family":"inet","name":TABLE,"handle":1}},{"table":{"family":"inet","name":"foreign","handle":9}}]})
        absent_listing=json.dumps({"nftables":[{"metainfo":{"json_schema_version":1}},{"table":{"family":"inet","name":"foreign","handle":9}}]})
        seen=[]
        def runner(args,**kwargs):
            seen.append(args)
            self.assertEqual(args[:3],["/usr/sbin/nft","-j","-n"])
            self.assertIn(args[3:],(["list","tables"],["list","table","inet",TABLE]))
            data=listing if args[-1]=="tables" else fixture()
            return subprocess.CompletedProcess(args,0,data,"")
        expected=inspect(fixture(),PROTECTED,BOOT,123)
        self.assertEqual(snapshot(PROTECTED,runner=runner,boot=lambda:BOOT,namespace=lambda:123),expected)
        self.assertEqual(len(seen),4)
        self.assertEqual(snapshot(PROTECTED,runner=lambda *a,**kw:subprocess.CompletedProcess([],0,absent_listing,""),boot=lambda:BOOT,namespace=lambda:123),absent())
        for values in ([listing,fixture(),fixture(handle=99),listing],[absent_listing,listing]):
            it=iter(values)
            with self.assertRaises(TransactionError):
                snapshot(PROTECTED,runner=lambda *a,**kw:subprocess.CompletedProcess([],0,next(it),""),boot=lambda:BOOT,namespace=lambda:123)

    def test_bound_plan_includes_boot_namespace_and_refuses_unowned_table(self):
        absent_listing=json.dumps({"nftables":[{"metainfo":{"json_schema_version":1}}]})
        owned_listing=json.dumps({"nftables":[{"metainfo":{"json_schema_version":1}},{"table":{"family":"inet","name":TABLE,"handle":1}}]})
        def runner(args,**kwargs):
            return subprocess.CompletedProcess(args,0,absent_listing,"")
        def observed(args,**kwargs):
            return subprocess.CompletedProcess(args,0,owned_listing if args[-1]=="tables" else fixture(),"")
        options={"release":"a"*64,"services":"b"*64,"runner":runner,"boot":lambda:BOOT,"namespace":lambda:123}
        original,plan=bound_plan(self.path,PROTECTED,"block","1.1.1.1",**options)
        self.assertEqual(original,absent());self.assertEqual(plan["after"]["addresses"],["1.1.1.1"])
        self.assertNotEqual(plan["release"],bound_plan(self.path,PROTECTED,"block","1.1.1.1",**{**options,"namespace":lambda:124})[1]["release"])
        with self.assertRaises(TransactionError):bound_plan(self.path,PROTECTED,"block","9.9.9.9",**{**options,"runner":observed})
        journal(self.path,value_for(inspect(fixture(),PROTECTED,BOOT,123)),initial=True)
        current,plan=bound_plan(self.path,PROTECTED,"block","9.9.9.9",**{**options,"runner":observed})
        self.assertTrue(current["present"]);self.assertEqual(plan["after"]["addresses"],["1.1.1.1","9.9.9.9"])
        with self.assertRaises(TransactionError):bound_plan(self.path,PROTECTED,"block","9.9.9.9",**{**options,"runner":observed,"namespace":lambda:124})

    def test_marker_rollback_only_exact_owned_candidate(self):
        before=inspect(fixture(),PROTECTED,BOOT,123)
        after=inspect(fixture(("1.1.1.1","9.9.9.9")),PROTECTED,BOOT,123)
        journal(self.path,value_for(after),initial=True)
        with self.assertRaises(TransactionError):restore_marker(self.path,before,after,after,rollback_proved=True)
        if os.geteuid()==0:
            self.assertTrue(restore_marker(self.path,before,after,before,rollback_proved=True))
            self.assertTrue(owned(self.path,before))
            self.assertTrue(restore_marker(self.path,absent(),before,absent(),rollback_proved=True))
            self.assertTrue(owned(self.path,absent()))
        else:
            with self.assertRaises(TransactionError):restore_marker(self.path,before,after,before,rollback_proved=True)

    def test_corrupt_marker_refused(self):
        a=inspect(fixture(),PROTECTED,BOOT,123)
        self.path.write_text('{}');self.path.chmod(0o600)
        self.assertFalse(owned(self.path,a))
        self.path.chmod(0o644)
        with self.assertRaises(TransactionError):owned(self.path,a)
if __name__=='__main__':unittest.main()
