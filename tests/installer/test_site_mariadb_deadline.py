import sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/"installer/debian"))
sys.path.insert(0,str(BASE/"agent/src"))
import unittest
from site_mariadb_deadline import budget,timeout,guard,begin_rollback
from site_hosting_transaction import TransactionError
class DeadlineTests(unittest.TestCase):
    def test_operation_and_separate_recovery_budget(self):
        tick=[10]
        with budget(clock=lambda:tick[0],operation=50,recovery=40):
            self.assertEqual(timeout(15),15)
            tick[0]=59;self.assertEqual(timeout(15),1)
            tick[0]=60
            with self.assertRaises(TransactionError):guard()
            begin_rollback();self.assertEqual(timeout(60),40)
            tick[0]=100
            with self.assertRaises(TransactionError):guard()
        self.assertEqual(timeout(30),30)
    def test_nesting_refused(self):
        with budget():
            with self.assertRaises(TransactionError):
                with budget():pass
