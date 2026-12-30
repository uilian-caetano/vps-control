import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import active_backup_dispatch as w
from hosting_request_receipt import read_exact
from site_backup_active_request import prepare,receipts
from site_hosting_transaction import journal
J="a4a39913-5ffa-47e7-936e-dc1577b9b14f"
P={"action":"backup-active-apply","slug":"demo","fingerprint":"a"*64,"admitted_bytes":1048576,
   "approval":"b"*64,"snapshot":True,"downtime":True}
class Tests(unittest.TestCase):
    def test_queue_replaced_or_missing_original_recovered_without_retirement(self):
        for replacement in (False,True):
            with self.subTest(replacement=replacement),tempfile.TemporaryDirectory() as d:
                root=Path(d);state=root/"state";queue=root/"queue";store=root/"store"
                for p in (state,queue,store):p.mkdir(mode=0o700)
                req=queue/(J+".hosting-request");result=state/(J+".json")
                req.write_text(json.dumps(P));req.chmod(0o600);uid=os.geteuid()
                _,q=read_exact(req,uid,w.validate_hosting)
                ledger=store/"requests";path,row=prepare(P,J,q,{"fixture":True},root=ledger,owner=uid,now=100,prove=lambda _:True)
                journal(path,{**row,"phase":"running"})
                req.unlink()
                if replacement:
                    req.write_text(json.dumps(P));req.chmod(0o600)
                result.write_text(json.dumps({"status":"running","action":P["action"]}))
                def recover(job,exact):
                    self.assertEqual(job,J);self.assertIsNone(exact)
                    journal(path,{**row,"phase":"recovered"})
                    return {"status":"review"}
                with patch.object(w,"REQUESTS",ledger),patch.object(w,"receipts",side_effect=lambda **kw:receipts(owner=uid,**kw)),patch.object(w,"publish",side_effect=lambda p,v:p.write_text(json.dumps(v))),patch.object(w,"retire") as retire:
                    self.assertTrue(w.recover_pending(state,queue,uid,lambda p:json.loads(p.read_text()),recover=recover))
                    self.assertEqual(json.loads(result.read_text()),{"status":"review","action":P["action"]})
                    self.assertEqual(req.exists(),replacement)
                    retire.assert_not_called()
                    self.assertFalse(w.recover_pending(state,queue,uid,lambda p:json.loads(p.read_text()),recover=lambda *_:self.fail("replayed")))
    def test_exact_success_projection_precedes_retirement(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);req=root/(J+".hosting-request");result=root/(J+".json")
            req.write_text(json.dumps(P));req.chmod(0o600)
            def runner(params,job,q):
                self.assertEqual((params,job),(P,J))
                self.assertEqual(json.loads(result.read_text())["status"],"running")
                return {"site":{"slug":"demo","runtime":"php"},"archive_id":"c"*64,"cipher_sha256":"d"*64,
                        "manifest_sha256":"e"*64,"files":2,"bytes":32}
            def retire(*_):self.assertEqual(json.loads(result.read_text())["status"],"done")
            with patch.object(w,"publish",side_effect=lambda p,v:p.write_text(json.dumps(v))),patch.object(w,"retire",side_effect=retire):
                self.assertEqual(w.process(req,os.geteuid(),result,P,runner=runner),"done")
                with self.assertRaises(ValueError):w.process(req,os.geteuid(),result,P,runner=lambda *_:self.fail("replay"))
if __name__=="__main__":unittest.main()
