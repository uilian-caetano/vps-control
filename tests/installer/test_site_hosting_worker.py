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
