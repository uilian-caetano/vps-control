import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import site_backup_worker as w

JOB="a4a39913-5ffa-47e7-936e-dc1577b9b14f"
PARAMS={"action":"backup-site-apply","slug":"demo","fingerprint":"a"*64,"admitted_bytes":65536,
        "approval":"b"*64,"snapshot":True}
class Tests(unittest.TestCase):
    def test_stale_marker_never_replays(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/(JOB+".hosting-request");path.touch()
            result=root/(JOB+".json");result.write_text('{"status":"running"}')
            with patch.object(w,"STATE",root),patch.object(w,"previous",side_effect=lambda p,g:json.loads(p.read_text())),patch.object(w,"publish",side_effect=lambda p,v,g:p.write_text(json.dumps(v))),patch.object(w,"retire") as retire:
                def prohibited(*_):self.fail("replayed interrupted mutation")
                w.process(path,PARAMS,{},100,runner=prohibited)
                self.assertEqual(json.loads(result.read_text()),{"status":"review"})
                retire.assert_called_once()
    def test_result_published_before_retire(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/(JOB+".hosting-request");path.touch();result=root/(JOB+".json")
            with patch.object(w,"STATE",root),patch.object(w,"previous",side_effect=lambda p,g:json.loads(p.read_text())),patch.object(w,"publish",side_effect=lambda p,v,g:p.write_text(json.dumps(v))):
                def runner(params,job):
                    self.assertEqual(json.loads(result.read_text())["status"],"running")
                    return {"status":"done"}
                def retire(*_):self.assertEqual(json.loads(result.read_text()),{"status":"done"})
                with patch.object(w,"retire",side_effect=retire):w.process(path,PARAMS,{},100,runner=runner)
    def test_replacement_marks_review(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/(JOB+".hosting-request");path.touch();result=root/(JOB+".json")
            with patch.object(w,"STATE",root),patch.object(w,"publish",side_effect=lambda p,v,g:p.write_text(json.dumps(v))),patch.object(w,"retire",side_effect=ValueError("replacement")):
                w.process(path,PARAMS,{},100,runner=lambda *_:{"status":"done"})
                self.assertEqual(json.loads(result.read_text()),{"status":"review"})
    def test_restore_contract_and_dispatch_receipt(self):
        params={"action":"backup-site-restore-apply","slug":"demo","fingerprint":"a"*64,
                "archive_id":"c"*64,"approval":"b"*64,"snapshot":True}
        self.assertTrue(w.validate_hosting(params))
        self.assertFalse(w.validate_hosting({**params,"snapshot":False}))
        self.assertFalse(w.validate_hosting({**params,"archive_id":"../other"}))
        self.assertFalse(w.validate_hosting({**params,"path":"/tmp/other"}))
        self.assertEqual(w.destination(params),"backup")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/(JOB+".hosting-request");path.touch();result=root/(JOB+".json")
            proof={"identity":tuple(range(9)),"sha256":"f"*64}
            with patch.object(w,"STATE",root),patch.object(w,"previous",side_effect=lambda p,g:json.loads(p.read_text())),patch.object(w,"publish",side_effect=lambda p,v,g:p.write_text(json.dumps(v))),patch.object(w,"retire") as retire:
                def restore_runner(p,j,q):
                    self.assertEqual((p,j,q),(params,JOB,proof))
                    self.assertEqual(json.loads(result.read_text())["status"],"running")
                    return {"status":"done","site_backup_result":"restored"}
                w.process(path,params,proof,100,restore_runner=restore_runner)
                self.assertEqual(json.loads(result.read_text())["site_backup_result"],"restored")
                retire.assert_called_once()
    def test_path_or_overlimit_not_accepted(self):
        self.assertFalse(w.validate_hosting({**PARAMS,"path":"/tmp/other"}))
        self.assertFalse(w.validate_hosting({**PARAMS,"admitted_bytes":33*1024*1024}))
        self.assertFalse(w.validate_hosting({**PARAMS,"snapshot":False}))
if __name__=="__main__":unittest.main()
