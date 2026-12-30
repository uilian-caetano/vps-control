import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_redis_maintenance import capacity,projection
from site_optional_database_budget import OptionalBudget

class RedisMaintenanceTests(unittest.TestCase):
    def test_lite_without_headroom_blocks(self):
        with self.assertRaises(RuntimeError):
            capacity(2,[192],OptionalBudget(0,0),available=lambda:700*1024,total=lambda:1024*1024,read_pressure=lambda:0)
    def test_optional_existing_and_new_reserved(self):
        self.assertTrue(capacity(2,[192],OptionalBudget(64,0),available=lambda:900*1024,total=lambda:2048*1024,read_pressure=lambda:0))
        with self.assertRaises(RuntimeError):
            capacity(2,[192],OptionalBudget(64,0),available=lambda:750*1024,total=lambda:2048*1024,read_pressure=lambda:0)
        with self.assertRaises(RuntimeError):
            capacity(0,[],OptionalBudget(0,0),available=lambda:900*1024,total=lambda:2048*1024,read_pressure=lambda:12)
    def test_mixed_reservation_no_modulo_inference(self):
        budget=OptionalBudget(64,350)
        self.assertTrue(capacity(2,[192],budget,available=lambda:1200*1024,total=lambda:4096*1024,read_pressure=lambda:0))
        with self.assertRaises(RuntimeError):
            capacity(2,[192],budget,available=lambda:850*1024,total=lambda:4096*1024,read_pressure=lambda:0)
        with self.assertRaises(RuntimeError):
            capacity(2,[192],414,available=lambda:1200*1024,total=lambda:4096*1024,read_pressure=lambda:0)
    def test_project_no_private_fields(self):
        value={'action':'activate','fingerprint':'a'*64,'site':{'slug':'sample','uid':1001},'services':{'private':'data'},'optional_mib':64}
        result=projection(value)
        self.assertEqual(set(result),{'action','site','fingerprint','memory_mib','volatile','approval'});self.assertEqual(result['memory_mib'],64)
        self.assertNotIn('uid',result)

if __name__=='__main__':unittest.main()
