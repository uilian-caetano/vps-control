import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_active_request import prepare,consume,collect,contract,pending
from site_hosting_transaction import TransactionError
P={"action":"backup-active-plan","slug":"demo","fingerprint":"a"*64,"admitted_bytes":1048576}
Q={"identity":tuple(range(9)),"sha256":"b"*64}
J="a4a39913-5ffa-47e7-936e-dc1577b9b14f"
class Tests(unittest.TestCase):
    def test_pending_survives_missing_queue_and_terminal_receipt_releases(self):
        with tempfile.TemporaryDirectory() as d:
            opts={"root":Path(d)/"requests","owner":os.geteuid()}
            self.assertFalse(pending(**opts))
            path,row=prepare(P,J,Q,{"fixture":True},now=100,prove=lambda _:True,**opts)
            self.assertTrue(pending(**opts))
            from site_hosting_transaction import journal
            journal(path,{**row,"phase":"review"})
            self.assertTrue(pending(**opts))
            journal(path,{**row,"phase":"recovered"})
            self.assertFalse(pending(**opts))
            journal(path,{**row,"phase":"unknown"})
            with self.assertRaises(TransactionError):pending(**opts)

    def test_exact_and_single_use(self):
        with tempfile.TemporaryDirectory() as d:
            opts={"root":Path(d)/"requests","owner":os.geteuid(),"now":100,"prove":lambda p:p=={"fixture":True}}
            path,row=prepare(P,J,Q,{"fixture":True},**opts)
            value={"site":"demo","admitted_bytes":1048576,"approval":"c"*64}
            self.assertEqual(consume("demo",J,lambda _:(P,Q),lambda *_:value,unit_proof=lambda:True,**opts),value)
            self.assertEqual(collect(path,row),value)
            with self.assertRaises(TransactionError):consume("demo",J,lambda _:(P,Q),lambda *_:value,unit_proof=lambda:True,**opts)
    def test_explicit_pause_and_snapshot(self):
        base={**P,"action":"backup-active-apply","approval":"c"*64,"snapshot":True,"downtime":True}
        self.assertEqual(contract(base),base)
        for extra in ({"downtime":False},{"snapshot":False},{"admitted_bytes":33554433},{"path":"/srv"}):
            with self.assertRaises(TransactionError):contract({**base,**extra})
    def test_lost_native_locks_block(self):
        with tempfile.TemporaryDirectory() as d:
            opts={"root":Path(d)/"requests","owner":os.geteuid(),"now":100}
            prepare(P,J,Q,{"fixture":True},prove=lambda _:True,**opts)
            with self.assertRaises(TransactionError):consume("demo",J,lambda _:(P,Q),lambda *_:self.fail("ran without locks"),
                    unit_proof=lambda:True,prove=lambda _:False,**opts)
