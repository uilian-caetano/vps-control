from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from panel_public_proxy import render, render_http_challenge, render_legacy_rejection


class ProxyTests(unittest.TestCase):
    def test_admin_port_distinct_from_hosted_sites(self):
        value = render("panel.example.net", allow_ips=["203.0.113.1"])
        self.assertIn("listen 8443 ssl;", value)
        self.assertIn("listen 8443 ssl default_server;", value)
        self.assertIn("ssl_reject_handshake on", value)
        self.assertNotIn("listen 443 ", value)
        self.assertIn("proxy_pass https://127.0.0.1:18443;", value)
        self.assertIn("proxy_ssl_verify on;", value)
        self.assertIn("location = / { absolute_redirect off; return 302 /login; }", value)
        self.assertIn("allow 203.0.113.1/32;", value)
        self.assertIn("deny all;", value)
        self.assertIn("if ($host != panel.example.net)", value)

    def test_explicit_public_mode_and_port(self):
        value = render("panel.example.net", 2083, allow_public=True)
        self.assertIn("listen 2083 ssl;", value)
        self.assertNotIn("deny all;", value)

    def test_refuse_invalid_access_policy(self):
        for values in ({}, {"allow_ips": ["0.0.0.0/0"]},
                       {"allow_ips": ["192.0.2.1"], "allow_public": True},
                       {"allow_ips": ["1.2.3.4; allow all;"]}):
            with self.assertRaises(ValueError):
                render("panel.example.net", **values)

    def test_challenge_only_and_retired_hostname(self):
        value = render_http_challenge("panel.example.net", "/var/lib/vps-control-acme/panel-example")
        self.assertIn("listen 80;", value)
        self.assertIn("location ^~ /.well-known/acme-challenge/", value)
        self.assertIn("location / { return 404; }", value)
        self.assertNotIn("proxy_pass", value)
        retired = render_legacy_rejection("panel.example.net")
        self.assertEqual(retired.count("listen 443 ssl;"), 1)
        self.assertIn("ssl_reject_handshake on;", retired)
        self.assertNotIn("proxy_pass", retired)
        self.assertNotIn("default_server", retired)

    def test_challenge_root_is_bounded(self):
        for root in ("/tmp", "/var/lib/vps-control-acme/panel-../x",
                     "/var/lib/vps-control-acme/panel-qa; return 200;", "/var/lib/vps-control-acme/panel-..bad"):
            with self.assertRaises(ValueError):
                render_http_challenge("panel.example.net", root)

    def test_refuse_injection_and_site_ports(self):
        for port in (80, 443, 18443, True, "8443", 22):
            with self.assertRaises(ValueError):
                render("panel.example.net", port, allow_public=True)
        with self.assertRaises(ValueError):
            render("panel.example.net; return 200;", allow_public=True)


if __name__ == "__main__":
    unittest.main()
