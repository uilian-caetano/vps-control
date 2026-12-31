import json,os,stat,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import server as s
class Tests(unittest.TestCase):
    def test_empty_status_protocol_only(self):
        req={"version":1,"request_id":"a4a39913-5ffa-47e7-936e-dc1577b9b14f","operation":"hosting.backup-info","params":{}}
        self.assertEqual(s.parse_request(json.dumps(req).encode())[1],"hosting_backup_info")
        req["params"]={"path":"/tmp"};self.assertEqual(s.parse_request(json.dumps(req).encode())[1],"invalid_request")
    def test_readiness_only_expected_state(self):
        job="a4a39913-5ffa-47e7-936e-dc1577b9b14f"
        params={"action":"backup-site-init-plan","slug":"demo","fingerprint":"a"*64}
        with patch.object(s,"site_backup_readiness",return_value={"status":"prepared"}),patch.object(s,"queue_site_job") as q:
            with self.assertRaises(OSError):s.queue_hosting(job,params)
            q.assert_not_called()
        with patch.object(s,"site_backup_readiness",return_value={"status":"not-prepared"}),patch.object(s,"queue_site_job",return_value={"ok":True}) as q:
            self.assertEqual(s.queue_hosting(job,params),{"ok":True});q.assert_called_once()
    def test_active_backup_requires_prepared_explicit_downtime_and_snapshot(self):
        job="a4a39913-5ffa-47e7-936e-dc1577b9b14f"
        params={"action":"backup-active-apply","slug":"demo","fingerprint":"a"*64,"approval":"b"*64,
                "admitted_bytes":1048576,"snapshot":True,"downtime":True}
        for invalid in ({**params,"downtime":False},{**params,"snapshot":False},{**params,"path":"/srv"},{**params,"admitted_bytes":65536}):
            self.assertFalse(s.validate_hosting(invalid))
        self.assertTrue(s.validate_hosting(params))
        with patch.object(s,"site_backup_readiness",return_value={"status":"review"}),patch.object(s,"queue_site_job") as q:
            with self.assertRaises(OSError):s.queue_hosting(job,params)
            q.assert_not_called()
        with patch.object(s,"site_backup_readiness",return_value={"status":"prepared"}),patch.object(s,"queue_site_job",return_value={"ok":True}) as q:
            self.assertEqual(s.queue_hosting(job,params),{"ok":True});q.assert_called_once()
    def test_installed_agent_reads_panel_build_not_opt_parent(self):
        self.assertEqual(s.active_build_path("/opt/vps-control/agent/server.py"),Path("/opt/vps-control-panel/BUILD"))
        self.assertEqual(s.active_build_path("/opt/vps-control-panel/agent/src/server.py"),Path("/opt/vps-control-panel/BUILD"))
        with self.assertRaises(ValueError):s.active_build_path("/opt/other/server.py")
        # Exact runtime path is resolved without reading arbitrary files.
        with patch.object(s,"__file__","/opt/vps-control/agent/server.py"),patch.object(Path,"resolve",lambda p:p),patch.object(os,"open",side_effect=FileNotFoundError) as opened:
            with self.assertRaises(FileNotFoundError):s.active_build()
            self.assertEqual(opened.call_args.args[0],Path("/opt/vps-control-panel/BUILD"))
    def test_stale_wrong_build_or_mode_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);root.chmod(0o750);path=root/"site-backup-ready.json"
            build=(Path(s.__file__).resolve().parents[2]/"BUILD").read_text().strip()
            original_lstat=Path.lstat;original_fstat=os.fstat
            def lstat(p,*args,**kw):
                st=original_lstat(p,*args,**kw)
                if p==root:return SimpleNamespace(st_uid=0,st_gid=os.getegid(),st_mode=st.st_mode)
                return st
            def fstat(fd):
                st=original_fstat(fd)
                return SimpleNamespace(st_uid=0,st_gid=os.getegid(),st_mode=st.st_mode,st_nlink=st.st_nlink,st_size=st.st_size)
            with patch.object(s,"HOSTING_RESULTS",root),patch.object(Path,"lstat",lstat),patch.object(os,"fstat",fstat):
                self.assertEqual(s.site_backup_readiness(now=100),{"status":"unavailable","reason":"projection-missing"})
                for val,mode,expected,why in [
                    ({"build":build,"status":"prepared","checked_at":100},0o640,"prepared","ready"),
                    ({"build":build,"status":"prepared","checked_at":54},0o640,"unavailable","projection-stale"),
                    ({"build":"000001","status":"prepared","checked_at":100},0o640,"unavailable","projection-version"),
                    ({"build":build,"status":"prepared","checked_at":100},0o644,"unavailable","projection-invalid"),
                    ({"build":build,"status":"review","reason":"log-recovery","checked_at":100},0o640,"review","log-recovery"),
                    ({"build":build,"status":"prepared","reason":"log-recovery","checked_at":100},0o640,"unavailable","projection-invalid"),
                    ({"build":build,"status":"review","reason":"/private/secret.key","checked_at":100},0o640,"unavailable","projection-invalid"),
                    ({"build":build,"status":"review","reason":["bad"],"checked_at":100},0o640,"unavailable","projection-invalid"),
                ]:
                    path.write_text(json.dumps(val));path.chmod(mode)
                    self.assertEqual(s.site_backup_readiness(now=100),{"status":expected,"reason":why})
if __name__=="__main__":unittest.main()
