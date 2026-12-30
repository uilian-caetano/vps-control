import os,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_pipeline import admission,limits,receipt,wait_ready
from site_hosting_transaction import TransactionError
import time
class Tests(unittest.TestCase):
    def test_capacity_reserve(self):
        m=1024*1024
        self.assertEqual(limits(m),(9*m,10*m))
        self.assertEqual(admission(m,600*1024,20*m,25*m,workers=1,python_mib=0,optional_mib=0),(9*m,10*m))
        for args in [(m,300*1024,20*m,25*m),(m,600*1024,1*m,25*m),(m,600*1024,20*m,1*m)]:
            with self.assertRaises(TransactionError):admission(*args,workers=1,python_mib=0,optional_mib=0)
    def test_private_receipt(self):
        r,w=os.pipe()
        try:
            os.write(w,b'ready\n{"files":1}\n');os.close(w);w=None
            wait_ready(r,time.monotonic()+1);self.assertEqual(receipt(r),{'files':1})
        finally:
            os.close(r)
            if w is not None:os.close(w)
    def test_refuses_child_failure_instead_of_readiness(self):
        r,w=os.pipe();os.close(w)
        try:
            with self.assertRaises(TransactionError):wait_ready(r,time.monotonic()+1)
        finally:os.close(r)
if __name__=='__main__':unittest.main()
