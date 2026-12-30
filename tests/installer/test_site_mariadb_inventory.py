import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_inventory import *
from site_specs import SiteSpec
from site_publication_plan import PublicationTarget

class MariaDBInventoryTests(unittest.TestCase):
    def setUp(self):
        self.base=baseline(['mysql','sys','information_schema','performance_schema'],[('root','localhost'),('mysql','localhost'),('mariadb.sys','localhost')])
        t=PublicationTarget(1,20,SiteSpec('sample','example.com'),('example.com',),'php')
        self.row=tenant_record(t,(1001,1001))
    def test_charge_shared_memory_once(self):
        schemas,accounts=expected_sets(self.base,[self.row])
        self.assertEqual(verify_inventory(self.base,[self.row],list(schemas),list(accounts)),350)
    def test_refuse_preexisting_orphan_and_extra_user(self):
        with self.assertRaises(ValueError):baseline(self.base['schemas']+['test'],[tuple(x) for x in self.base['accounts']])
        schemas,accounts=expected_sets(self.base,[self.row])
        with self.assertRaises(ValueError):verify_inventory(self.base,[self.row],list(schemas)+['unknown'],list(accounts))
        with self.assertRaises(ValueError):verify_inventory(self.base,[self.row],list(schemas),list(accounts)+[('external','%')])
    def test_persistent_delete_guard_and_duplicate(self):
        with self.assertRaises(ValueError):require_unassigned('sample',[self.row])
        self.assertTrue(require_unassigned('other',[self.row]))
        with self.assertRaises(ValueError):expected_sets(self.base,[self.row,self.row])
if __name__=='__main__':unittest.main()
