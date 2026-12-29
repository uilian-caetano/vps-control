from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_hosting_guard import occupied_nginx_names, safe_pool_inventory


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

if __name__ == "__main__":
    unittest.main()
