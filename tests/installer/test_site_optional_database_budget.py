import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_optional_database_budget import OptionalBudget

class Tests(unittest.TestCase):
    def test_exact_split(self):
        value=OptionalBudget(128,350)
        self.assertEqual((value.redis_sites,value.mariadb_active,value.total),(2,True,478))
        self.assertTrue(value.proof(OptionalBudget(192,350),'redis','activate'))
        for a,b in [(350,0),(128,351),(False,0),(0,700),(-64,0)]:
            with self.assertRaises(ValueError):OptionalBudget(a,b)
    def test_no_lite_mariadb(self):
        value=OptionalBudget(64,0)
        self.assertFalse(value.authorize(component='mariadb',total=963,available=900,pressure=0,hosting_reserved=128)['allowed'])
        self.assertTrue(value.authorize(component='mariadb',total=2048,available=1500,pressure=0,hosting_reserved=128)['allowed'])
        self.assertTrue(value.proof(OptionalBudget(64,350),'mariadb','activate'))
    def test_redis_with_maria(self):
        value=OptionalBudget(64,350)
        result=value.authorize(component='redis',total=2048,available=1500,pressure=0,hosting_reserved=128)
        self.assertTrue(result['allowed']);self.assertEqual(result['existing_optional_mib'],414)
        self.assertTrue(value.proof(OptionalBudget(0,350),'redis','deactivate'))
        with self.assertRaises(ValueError):value.proof(OptionalBudget(0,0),'redis','deactivate')
        with self.assertRaises(ValueError):value.prospective('mariadb','deactivate')
        with self.assertRaises(ValueError):value.prospective('mariadb','activate')
if __name__=='__main__':unittest.main()
