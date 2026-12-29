from pathlib import Path
import sys
import unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_tls_status import record


class StatusTests(unittest.TestCase):
    def test_verified_expiry_metadata(self):
        candidate={"slug":"demo-site","domains":["example.net","www.example.net"]}
        with patch("site_tls_status.subprocess.run",return_value=Mock(stdout="notAfter=Mar 29 12:00:00 2027 GMT\n")):
            result=record(candidate,Path("/tmp/cert.pem"),now=1800000000)
        self.assertEqual(result["slug"],"demo-site")
        self.assertEqual(result["domains"],candidate["domains"])
        self.assertEqual(result["checked_at"],1800000000)
        self.assertGreater(result["expires_at"],result["checked_at"])

    def test_expired_or_bad_domains_rejected(self):
        with patch("site_tls_status.subprocess.run",return_value=Mock(stdout="notAfter=Jan  1 00:00:00 2020 GMT\n")):
            with self.assertRaises(RuntimeError):
                record({"slug":"demo-site","domains":["example.net"]},Path("/tmp/cert.pem"),now=1800000000)
        with self.assertRaises(ValueError):
            record({"slug":"../outside","domains":["example.net"]},Path("/tmp/cert.pem"),now=1800000000)


if __name__=="__main__":
    unittest.main()
