import sys,unittest,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from types import SimpleNamespace
from site_specs import SiteSpec
from site_mariadb_inventory import baseline,digest
from site_mariadb_tenant_maintenance import material,create_transaction,expected
from site_hosting_transaction import TransactionError
class Runtime:
    def __init__(self,value,fail=None):
        self.value=value;self.step=0;self.fail=fail;self.rows=[];self.marker=None
    def before(self,v):return v==self.value
    def objects(self):
        s,a=expected(self.value,self.step);return sorted(s),sorted(a)
    def protected(self,v):return True
    def record(self,r,*,initial):self.rows.append(r.copy())
    def ddl(self,plan,index):
        self.step=index+1
        if self.fail==index:raise RuntimeError('uncertain')
        return True
    def tenant_proof(self,p):return self.fail!='proof'
    def commit(self,r):self.marker=r;return True
    def complete(self,v):return self.marker==v['target'] and self.fail!='commit'
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=SimpleNamespace(site=SiteSpec('dbproof','dbproof.example.net'),id=1,created_at=2,fingerprint='a'*64)
        schemas=['information_schema','mysql','performance_schema','sys']
        accounts=[('root','localhost'),('mysql','localhost'),('mariadb.sys','localhost')]
        self.value=material(self.t,(1001,1001),{'active':236,'rollback':235},baseline(schemas,accounts),[],schemas,accounts,{'ssh':'active'})
        self.job=str(uuid.uuid4())
    def execute(self,r,**kwargs):
        return create_transaction(r,self.t,self.value,self.job,digest(self.value),confirmed=True,snapshot=True,**kwargs)
    def test_success_exact_order(self):
        r=Runtime(self.value);self.assertEqual(self.execute(r),self.value['target'])
        self.assertEqual([x['phase'] for x in r.rows],['preparing','database-pending','user-pending','grant-pending','committing','done'])
    def test_uncertain_never_drops(self):
        for failure in (0,1,2,'proof','commit'):
            r=Runtime(self.value,fail=failure)
            with self.assertRaises((RuntimeError,TransactionError)): self.execute(r)
            self.assertEqual(r.rows[-1]['phase'],'review')
            self.assertGreaterEqual(r.step,1)
    def test_approval_required(self):
        r=Runtime(self.value)
        with self.assertRaises(TransactionError):create_transaction(r,self.t,self.value,self.job,'b'*64,confirmed=True,snapshot=True)
        self.assertEqual(r.rows,[])
if __name__=='__main__':unittest.main()
