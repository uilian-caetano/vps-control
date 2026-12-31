import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"agent/src"))
import hosting_worker as worker


class HostingWorkerTests(unittest.TestCase):
    def test_inline_deploy_fixed_source_and_result(self):
        import base64,hashlib
        raw=b"app = None";job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        params={"action":"python-deploy","slug":"sample","fingerprint":"a"*64,"source":base64.b64encode(raw).decode(),
                "source_sha":hashlib.sha256(raw).hexdigest(),"snapshot":True}
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
        with patch("site_python_inline_deploy.deploy",return_value={"status":"done","code":"b"*64}) as call:
            self.assertEqual(worker.execute_python_deploy(params,job),{"status":"done","python_result":"deployed"})
            call.assert_called_once_with("sample","a"*64,job,raw,params["source_sha"],confirm=True,snapshot_confirmed=True)
        with patch("site_python_inline_deploy.deploy",return_value={"status":"rolled_back"}):
            self.assertEqual(worker.execute_python_deploy(params,job),{"status":"failed","python_result":"rolled_back"})
        with patch("site_python_inline_deploy.deploy",side_effect=RuntimeError("aguarde proxima atualizacao QA antes do ensaio")):
            self.assertEqual(worker.execute_python_deploy(params,job),{"status":"failed","python_result":"window"})
        with self.assertRaises(ValueError):worker.command(params)

    def test_backup_status_safe_projection(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
        value={"status":"recent","timer_ready":True,"count":2,"latest_at":1000,"latest_bytes":100,"last_service_at":1010}
        with patch("site_panel_backup_status.status",return_value=value):
            self.assertEqual(worker.execute_backup_status({"action":"backup-status"},job),{"status":"done","backup_status":value})
        with patch("site_panel_backup_status.status",return_value={**value,"key":"unknown"}):
            self.assertEqual(worker.execute_backup_status({"action":"backup-status"},job),{"status":"review"})
        with self.assertRaises(ValueError):worker.execute_backup_status({"action":"backup-status","path":"/tmp"},job)

    def test_redis_site_plan_apply_fixed(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
        params={"action":"redis-plan","slug":"sample","fingerprint":"a"*64,"operation":"activate"}
        value={"action":"activate","site":"sample","fingerprint":"a"*64,"memory_mib":64,"volatile":True,"approval":"b"*64}
        with patch("site_redis_maintenance.plan",return_value=value) as call:
            self.assertEqual(worker.execute_redis_site(params,job),{"status":"done","redis_plan":value})
            call.assert_called_once_with("sample","a"*64,"activate",job)
        apply=params|{"action":"redis-apply","approval":"b"*64,"snapshot":True}
        with patch("site_redis_maintenance.apply",return_value={"status":"done","socket":"/run/vps-redis-sample/redis.sock"}) as call:
            self.assertEqual(worker.execute_redis_site(apply,job),{"status":"done","redis_result":"activated","redis_site":"sample"})
            call.assert_called_once_with("sample","a"*64,"activate",job,"b"*64,confirm=True,snapshot=True)
        with patch("site_redis_maintenance.apply",return_value={"status":"done","socket":"/tmp/unknown"}):
            self.assertEqual(worker.execute_redis_site(apply,job),{"status":"review"})

    def test_redis_smoke_fixed_gate(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
        with patch("site_redis_ready.check",return_value=False):
            self.assertEqual(worker.execute_redis_smoke({"action":"redis-status"},job),{"status":"done","redis_result":"not-ready"})
        with patch("site_redis_ready.verify_and_enable",return_value={"status":"done","redis_ready":True}) as call:
            self.assertEqual(worker.execute_redis_smoke({"action":"redis-smoke","snapshot":True},job),{"status":"done","redis_result":"ready"})
            call.assert_called_once_with(job,confirm=True,snapshot=True)
        with self.assertRaises(ValueError):worker.execute_redis_smoke({"action":"redis-smoke","snapshot":False},job)

    def test_timezone_fixed_plan_and_apply(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
        plan={"current":"Etc/UTC","desired":"America/Sao_Paulo","ready":False,"approval":"a"*64}
        with patch("site_timezone_maintenance.plan",return_value=plan) as call:
            self.assertEqual(worker.execute_timezone({"action":"timezone-plan"},job),{"status":"done","timezone_plan":plan});call.assert_called_once_with(job)
        with patch("site_timezone_maintenance.plan",return_value={**plan,"current":"../secret"}):
            self.assertEqual(worker.execute_timezone({"action":"timezone-plan"},job),{"status":"failed","timezone_result":"unavailable"})
        params={"action":"timezone-apply","approval":"a"*64,"snapshot":True}
        with patch("site_timezone_maintenance.apply",return_value={"status":"done","timezone":"America/Sao_Paulo"}) as call:
            self.assertEqual(worker.execute_timezone(params,job),{"status":"done","timezone_result":"applied"})
            call.assert_called_once_with(job,"a"*64,confirm=True,snapshot=True)
        with patch("site_timezone_maintenance.apply",side_effect=RuntimeError("plano de fuso mudou")):
            self.assertEqual(worker.execute_timezone(params,job),{"status":"failed","timezone_result":"stale"})
        with self.assertRaises(ValueError):worker.command(params)

    def test_cli_fixed(self):
        args=worker.command({"action":"reserve","slug":"sample"})
        self.assertTrue(args[3].endswith("/bind_site_inventory.py"))
        self.assertEqual(args[4:], ["reserve", "sample"])
        args=worker.command({"action":"activate","slug":"sample"})
        self.assertTrue(args[3].endswith("/activate_hosting_site.py"))
        self.assertEqual(args[4:], ["activate","sample","--confirm"])
        args=worker.command({"action":"dns-create","slug":"sample"})
        self.assertTrue(args[3].endswith("/site_cloudflare_admin.py"))
        self.assertEqual(args[4:], ["create","sample","--confirm"])
        args=worker.command({"action":"tls-enable","slug":"sample"})
        self.assertTrue(args[3].endswith("/activate_hosting_tls.py"))
        self.assertEqual(args[4:], ["sample","--confirm"])
        for invalid in ({"action":"shell","slug":"sample"},
                        {"action":"activate","slug":"../bad"},
                        {"action":"reserve","slug":"sample","database":"/tmp/other"}):
            with self.assertRaises(ValueError):
                worker.command(invalid)

    def test_cloudflare_envelope_stdin_only(self):
        params={"slug":"sample","action":"dns-configure","zone_name":"example.net",
                "zone_id":"a"*32,"ciphertext":"A"*512}
        with patch.object(worker.subprocess,"run") as run:
            worker.execute(params)
            args=run.call_args.args[0]
            self.assertEqual(args[4:],["configure-envelope","--confirm"])
            self.assertNotIn(params["ciphertext"],args)
            self.assertEqual(json.loads(run.call_args.kwargs["input"]),params)
            self.assertEqual(run.call_args.kwargs["stdout"],subprocess.DEVNULL)
            self.assertEqual(run.call_args.kwargs["stderr"],subprocess.DEVNULL)

    def test_zone_commands_encrypted_input(self):
        p={"action":"dns-zone-configure","zone_name":"example.net","zone_id":"a"*32,"ciphertext":"A"*512}
        with patch.object(worker.subprocess,"run") as run:
            worker.execute(p)
            args=run.call_args.args[0];self.assertTrue(args[3].endswith("/site_cloudflare_registry.py"))
            self.assertEqual(args[4:],["configure-envelope","--confirm"])
            self.assertEqual(json.loads(run.call_args.kwargs["input"]),p)
        self.assertEqual(worker.command({"action":"dns-zone-enable"})[4:],["promote-legacy","--confirm"])

    def test_publication_command_contract(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        p={"slug":"sample","action":"publish","fingerprint":"a"*64,"retry":True}
        with self.assertRaises(ValueError):worker.command(p)
        args=worker.publication_command(p,job)
        self.assertTrue(args[3].endswith("/site_publication_runner.py"))
        self.assertEqual(args[4:],["sample","a"*64,job,"--confirm","--retry"])
        self.assertNotIn("--retry",worker.publication_command(p,job,continuation=True))
        for bad in ({**p,"fingerprint":"bad"},{**p,"retry":1},{**p,"command":"shell"}):
            with self.assertRaises(ValueError):worker.publication_command(bad,job)

    def test_removal_command_contract(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        p={"slug":"sample","action":"remove","fingerprint":"a"*64,"domain":"sample.example.net"}
        args=worker.removal_command(p,job)
        self.assertTrue(args[3].endswith("/site_removal.py"))
        self.assertEqual(args[4:],["remove","sample","a"*64,job,"--confirm","--domain","sample.example.net"])
        resume={**p,"action":"remove-resume"}
        self.assertEqual(worker.removal_command(resume,job)[4:],["remove-resume","sample","a"*64,job,"--confirm","--domain","sample.example.net"])
        with self.assertRaises(ValueError):worker.command(resume)
        with self.assertRaises(ValueError):worker.removal_command({**resume,"previous_job":job},job)
        for bad in ({**p,"fingerprint":"bad"},{**p,"domain":"../x"},{**p,"retry":True}):
            with self.assertRaises(ValueError):worker.removal_command(bad,job)

    def test_removal_diagnostic_is_bounded_and_no_unknown_success(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        p={"slug":"sample","action":"remove","fingerprint":"a"*64,"domain":"sample.example.net"}
        for code,stdout,expected in (
            (0,b'{"status":"done"}\n',{"status":"done","stage":"complete"}),
            (1,b'{"status":"review","reason":"renewal"}\n',{"status":"review","stage":"remove","reason":"renewal"}),
            (1,b'{"status":"review","reason":"private provider body"}',{"status":"review","stage":"remove","reason":"unknown"}),
            (0,b'garbage',{"status":"review","stage":"remove","reason":"unknown"}),
            (1,b'{"status":"done"}',{"status":"review","stage":"remove","reason":"unknown"})):
            with patch.object(worker.subprocess,"run",return_value=subprocess.CompletedProcess([],code,stdout=stdout)):
                self.assertEqual(worker.execute_removal(p,job),expected)

    @unittest.skipUnless(sys.platform.startswith("linux"), "POSIX queue")
    def test_removal_interrupted_never_repeats(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        params={"slug":"sample","action":"remove","fingerprint":"a"*64,"domain":"sample.example.net"}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);root.chmod(0o750);request=root/(job+".hosting-request");result=root/(job+".json")
            request.write_text(json.dumps(params));request.chmod(0o600)
            with patch.object(worker,"STATE",root),patch.object(worker,"execute_removal") as run:
                run.side_effect=subprocess.CalledProcessError(1,["fixed"])
                worker.process(request,os.getuid());self.assertFalse(request.exists())
                projected=json.loads((root/"publication-status/sample.json").read_text())
                self.assertEqual((projected["status"],projected["stage"]),("review","remove"))
                request.write_text(json.dumps(params));request.chmod(0o600)
                result.write_text(json.dumps({"status":"running",**params}))
                worker.process(request,os.getuid());run.assert_called_once()
                self.assertEqual(json.loads(result.read_text()),{"status":"review"})

    @unittest.skipUnless(sys.platform.startswith("linux"), "POSIX queue")
    def test_publication_continuation_and_interrupted_refusal(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        params={"slug":"sample","action":"publish","fingerprint":"a"*64,"retry":False}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);root.chmod(0o750);request=root/(job+".hosting-request");result=root/(job+".json")
            with patch.object(worker,"STATE",root),patch.object(worker,"run_publication") as run:
                request.write_text(json.dumps(params));request.chmod(0o600)
                run.side_effect=[{"status":"pending","stage":"dns"},{"status":"pending","stage":"http"},{"status":"done","stage":"complete"}]
                worker.process(request,os.getuid());self.assertTrue(request.exists())
                self.assertEqual(json.loads(result.read_text()),worker.continuation_value(params,"dns"))
                worker.process(request,os.getuid());self.assertTrue(request.exists())
                worker.process(request,os.getuid());self.assertFalse(request.exists())
                self.assertEqual(json.loads(result.read_text()),{"status":"done","stage":"complete"})
                projected=json.loads((root/"publication-status/sample.json").read_text())
                self.assertEqual((projected["status"],projected["stage"],projected["fingerprint"]),("done","complete","a"*64))
                self.assertEqual([call.kwargs["continuation"] for call in run.call_args_list],[False,True,True])
                request.write_text(json.dumps(params));request.chmod(0o600)
                result.write_text(json.dumps({"status":"running"}))
                worker.process(request,os.getuid());self.assertEqual(run.call_count,3)
                self.assertEqual(json.loads(result.read_text()),{"status":"review"})

    @unittest.skipUnless(sys.platform.startswith("linux"), "POSIX queue")
    def test_running_and_failed_do_not_repeat(self):
        job="4a1be4bf-8a33-4511-82fa-e9b6ce567193"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            request=root/(job+".hosting-request")
            result=root/(job+".json")
            with patch.object(worker,"STATE",root), patch.object(worker,"execute") as execute:
                request.write_text(json.dumps({"action":"activate","slug":"sample"}))
                request.chmod(0o600)
                execute.side_effect=subprocess.CalledProcessError(1,["fixed"])
                worker.process(request,os.getuid())
                self.assertEqual(json.loads(result.read_text()),{"status":"review"})
                self.assertFalse(request.exists())
                request.write_text(json.dumps({"action":"activate","slug":"sample"}))
                request.chmod(0o600)
                result.write_text(json.dumps({"status":"running"}))
                worker.process(request,os.getuid())
                self.assertEqual(json.loads(result.read_text()),{"status":"review"})
                execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
