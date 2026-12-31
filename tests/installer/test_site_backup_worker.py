import json,stat,sys,tempfile,unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import site_backup_worker as w

JOB="a4a39913-5ffa-47e7-936e-dc1577b9b14f"
PARAMS={"action":"backup-site-apply","slug":"demo","fingerprint":"a"*64,"admitted_bytes":65536,
        "approval":"b"*64,"snapshot":True}
class Tests(unittest.TestCase):
    def test_retirement_folder_exact_creation_identities(self):
        # Ordinary and dedicated workers have different primary groups but
        # the protected retirement directory is always root-owned mode 0700.
        from unittest.mock import Mock
        path=Mock();path.resolve.return_value=path
        for gid in (0,123):
            path.lstat.return_value=SimpleNamespace(st_mode=stat.S_IFDIR|0o700,st_uid=0,st_gid=gid)
            w.checked_folder(path,0,0,0o700,alternate_gid=123)
        for uid,gid,mode in ((0,987,0o700),(123,123,0o700),(0,123,0o750),(0,123,0o770)):
            path.lstat.return_value=SimpleNamespace(st_mode=stat.S_IFDIR|mode,st_uid=uid,st_gid=gid)
            with self.assertRaises(ValueError):w.checked_folder(path,0,0,0o700,alternate_gid=123)
        path.lstat.return_value=SimpleNamespace(st_mode=stat.S_IFLNK|0o700,st_uid=0,st_gid=123)
        with self.assertRaises(ValueError):w.checked_folder(path,0,0,0o700,alternate_gid=123)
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
    def test_full_archive_inventory_last_page_and_slots(self):
        sys.path.insert(0,str(w.ROOT/"installer/debian"))
        import site_backup_verify_archive as v
        rows=[{"archive_id":f"{i:064x}","files":1,"bytes":4,"encrypted_bytes":16,"recorded_at":1} for i in range(64)]
        value={"status":"recorded","archives":rows,"verified_content":False,"history_remaining":0}
        params={"action":"backup-site-list","slug":"demo","fingerprint":"a"*64,"offset":60}
        with patch.object(v,"list_archives",return_value=value):
            r=w.execute(params,JOB)["site_backup_inventory"]
            self.assertEqual(r["archives"],rows[60:])
            self.assertIsNone(r["next"]);self.assertEqual(r["history_remaining"],0)
        for bad in (True,-1,65,1):
            with patch.object(v,"list_archives",return_value={**value,"history_remaining":bad}):
                with self.assertRaises(ValueError):w.execute(params,JOB)
    def test_path_or_overlimit_not_accepted(self):
        self.assertFalse(w.validate_hosting({**PARAMS,"path":"/tmp/other"}))
        self.assertFalse(w.validate_hosting({**PARAMS,"admitted_bytes":33*1024*1024}))
        self.assertFalse(w.validate_hosting({**PARAMS,"snapshot":False}))
if __name__=="__main__":unittest.main()
