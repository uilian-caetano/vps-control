from pathlib import Path
import sys
import unittest
from unittest import mock
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_hosting_guard import occupied_nginx_names, safe_pool_inventory, wait_http_probe


class GuardTests(unittest.TestCase):
    def test_exact_names_and_comments(self):
        self.assertEqual(occupied_nginx_names("""
           # server_name *.example.com;
           server { server_name _; }
           server {
             server_name "one.example.com"
               two.example.com;
           }
           server { server_name localhost; }
        """), {"one.example.com", "two.example.com"})

    def test_unknown_match_rules_fail_closed(self):
        for value in ("*.example.com", ".example.com", "~^example", "$hostname", "bad;"):
            if value == "bad;":
                # Missing suffix cannot be an accepted exact public name.
                value = "bad"
            with self.subTest(value=value), self.assertRaises(ValueError):
                occupied_nginx_names("server { server_name " + value + "; }")

    def test_pool_conflict(self):
        safe_pool_inventory(["[www]\nlisten = /run/php/php8.4-fpm.sock"], "vps-site-alpha", "/run/php/vps-site-alpha.sock")
        for value in ("[vps-site-alpha]", "listen = /run/php/vps-site-alpha.sock", "user = vps-site-alpha"):
            with self.assertRaises(ValueError):
                safe_pool_inventory([value], "vps-site-alpha", "/run/php/vps-site-alpha.sock")

    def test_reload_grace_requires_exact_nonce(self):
        with mock.patch("site_hosting_guard.http.client.HTTPConnection") as connect, \
             mock.patch("site_hosting_guard.time.sleep"):
            response = connect.return_value.getresponse
            response.side_effect = [mock.Mock(status=404), mock.Mock(status=502), mock.Mock(status=200, **{"read.return_value": b"nonce"})]
            wait_http_probe("127.0.0.1", "alpha.example.com", "probe.php", "nonce", time.monotonic()+2)
            self.assertEqual(connect.call_count, 3)
            response.side_effect = None
            response.return_value = mock.Mock(status=200, **{"read.return_value": b"wrong"})
            with self.assertRaisesRegex(RuntimeError,"divergente"):
                wait_http_probe("127.0.0.1", "alpha.example.com", "probe.php", "nonce", time.monotonic()+2)
            self.assertEqual(connect.call_count, 4)

    def test_probe_deadline_and_unexpected_status(self):
        with mock.patch("site_hosting_guard.http.client.HTTPConnection") as connect:
            with self.assertRaisesRegex(RuntimeError,"indisponivel"):
                wait_http_probe("127.0.0.1", "alpha.example.com", "probe.php", "nonce", time.monotonic()-1)
            connect.assert_not_called()
            connect.return_value.getresponse.return_value = mock.Mock(status=301)
            with self.assertRaisesRegex(RuntimeError,"divergente"):
                wait_http_probe("127.0.0.1", "alpha.example.com", "probe.php", "nonce", time.monotonic()+2)

if __name__ == "__main__":
    unittest.main()
