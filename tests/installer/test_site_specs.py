"""Validate site identifiers before any privileged filesystem operation."""
import importlib.util
from pathlib import Path
import unittest


SPEC = importlib.util.spec_from_file_location(
    "site_specs", Path(__file__).resolve().parents[2] / "installer/debian/site_specs.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
import sys
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class SiteSpecTests(unittest.TestCase):
    def test_local_site_templates_are_scoped(self):
        site = MODULE.SiteSpec("demo-1", "demo.test", local=True)
        self.assertEqual(site.user, "vps-site-demo-1")
        self.assertIn("pm.max_children = 2", site.fpm_pool())
        self.assertIn("server_name demo.test;", site.nginx_http())
        self.assertIn("listen 127.0.0.1:8080;", site.nginx_http())

    def test_bad_names_are_rejected(self):
        for slug, domain in [
            ("../demo", "demo.test"), ("UPPER", "demo.test"),
            ("demo", "127.0.0.1"), ("demo", "demo..test"),
            ("demo", "evil.com; include /etc/passwd"),
            ("demo", "evil.local"),
        ]:
            with self.subTest(slug=slug, domain=domain), self.assertRaises(ValueError):
                MODULE.SiteSpec(slug, domain, local=True)

    def test_public_site_rejects_test_tld_and_unknown_php(self):
        with self.assertRaises(ValueError):
            MODULE.SiteSpec("demo", "demo.test")
        with self.assertRaises(ValueError):
            MODULE.SiteSpec("demo", "demo.example.org", php_version="8.3")


if __name__ == "__main__":
    unittest.main()
