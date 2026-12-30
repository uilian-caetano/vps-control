import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_restore_request import prepare,consume,collect,contract
from site_hosting_transaction import TransactionError
P={"action":"backup-site-restore-plan","slug":"demo","fingerprint":"a"*64,"archive_id":"b"*64}
Q={"identity":tuple(range(9)),"sha256":"c"*64}
J="a4a39913-5ffa-47e7-936e-dc1577b9b14f"
class Tests(unittest.TestCase):
    def fixture(self,d):return dict(root=Path(d)/"requests",owner=os.geteuid(),now=100)
    def test_single_use_exact_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            opts=self.fixture(d);path,row=prepare(P,J,Q,**opts)
            result={"site":"demo","archive_id":"b"*64,"approval":"d"*64}
            self.assertEqual(consume("demo",J,lambda _:(P,Q),lambda *_:result,proof=lambda:True,**opts),result)
            self.assertEqual(collect(path,row),result)
            with self.assertRaises(TransactionError):consume("demo",J,lambda _:(P,Q),lambda *_:result,proof=lambda:True,**opts)
    def test_changed_queue_refused_before_callback(self):
        with tempfile.TemporaryDirectory() as d:
            opts=self.fixture(d);prepare(P,J,Q,**opts)
            with self.assertRaises(TransactionError):consume("demo",J,lambda _:(P,{**Q,"sha256":"0"*64}),lambda *_:self.fail("executed"),proof=lambda:True,**opts)
    def test_failed_callback_never_replays(self):
        with tempfile.TemporaryDirectory() as d:
            opts=self.fixture(d);applied={**P,"action":"backup-site-restore-apply","approval":"d"*64,"snapshot":True};prepare(applied,J,Q,**opts)
            with self.assertRaises(RuntimeError):consume("demo",J,lambda _:(applied,Q),lambda *_:(_ for _ in ()).throw(RuntimeError("fixture")),proof=lambda:True,**opts)
            with self.assertRaises(TransactionError):prepare(P,"a4a39913-5ffa-47e7-936e-dc1577b9b150",Q,**opts)
    def test_apply_contract(self):
        for changes in ({"slug":"../bad"},{"action":"backup-site-restore-apply","approval":"d"*64,"snapshot":False},{"path":"/tmp"}):
            with self.assertRaises((TransactionError,ValueError)):contract({**P,**changes})
        self.assertTrue(contract({**P,"action":"backup-site-restore-apply","approval":"d"*64,"snapshot":True})["snapshot"])
