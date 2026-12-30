import json,os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_firewall_inventory import TABLE,expected_match
from site_firewall_ownership import inspect,absent,owned,value_for,commit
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
    def test_corrupt_marker_refused(self):
        a=inspect(fixture(),PROTECTED,BOOT,123)
        self.path.write_text('{}');self.path.chmod(0o600)
        self.assertFalse(owned(self.path,a))
        self.path.chmod(0o644)
        with self.assertRaises(TransactionError):owned(self.path,a)
if __name__=='__main__':unittest.main()
