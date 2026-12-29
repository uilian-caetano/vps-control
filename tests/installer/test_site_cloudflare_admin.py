from pathlib import Path
import sys
import os,stat,tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_cloudflare_admin import operation, validate_config
from site_specs import SiteSpec


class AdminDnsTests(unittest.TestCase):
    def setUp(self):
        self.site = SiteSpec("demo", "site.example.net")
        self.names = ["site.example.net", "www.site.example.net"]
        self.config = {"zone_id": "a" * 32, "zone_name": "example.net", "allowed_domains": self.names}
        self.factory = Mock()
        self.client = self.factory.return_value
        self.ips = {"8.8.8.8"}

    def test_plan_does_not_mutate(self):
        self.client.plan.return_value = []
        result = operation(self.site, self.names, self.ips, self.config, "secret", client_type=self.factory)
        self.assertEqual(result, {"domains": self.names, "missing": [], "written": False})
        self.client.create_missing.assert_not_called()
        self.assertEqual(self.client.plan.call_count, 2)

    def test_all_names_must_be_approved_before_api_call(self):
        with self.assertRaises(ValueError):
            operation(self.site, self.names + ["mail.example.net"], self.ips, self.config, "secret",
                      apply=True, client_type=self.factory)
        self.factory.assert_not_called()

    def test_preflight_covers_all_names_before_write(self):
        self.client.plan.side_effect = [[], ValueError("conflict")]
        with self.assertRaises(ValueError):
            operation(self.site, self.names, self.ips, self.config, "secret", apply=True, client_type=self.factory)
        self.client.create_missing.assert_not_called()

    def test_create_and_recheck(self):
        self.client.plan.return_value = []
        self.client.create_missing.return_value = ["id"]
        result = operation(self.site, self.names, self.ips, self.config, "secret", apply=True, client_type=self.factory)
        self.assertEqual(result["created_count"], 2)
        self.assertEqual(self.client.plan.call_count, 4)
        self.assertEqual(self.client.create_missing.call_count, 2)
        for call in self.client.create_missing.call_args_list:
            self.assertEqual(call.kwargs, {"confirm": True})

    def test_config_rejects_out_of_zone_and_duplicates(self):
        for names in (["outside-example.net"], ["site.example.net"] * 2, []):
            with self.assertRaises(ValueError):
                validate_config({**self.config, "allowed_domains": names})

    def test_fingerprinted_python_dns_preflight_rejects_wrong_identity(self):
        from site_cloudflare_admin import execute
        from site_publication_plan import PublicationTarget
        target=PublicationTarget(1,2,self.site,tuple(self.names),"python-wsgi")
        with tempfile.TemporaryDirectory() as folder, \
             patch("activate_hosting_site.LOCK",Path(folder)/"lock"), \
             patch("site_cloudflare_admin.os.geteuid",return_value=0), \
             patch("site_cloudflare_admin.os.fstat",return_value=SimpleNamespace(st_mode=stat.S_IFREG|0o600,st_uid=0,st_nlink=1)), \
             patch("site_publication_inventory.load",return_value=(target,"reserved",set())), \
             patch("activate_python_http.verify_runtime") as runtime, \
             patch("activate_hosting_site.verify_account"), \
             patch("activate_hosting_site.read_ips",return_value=self.ips), \
             patch("site_cloudflare_registry.select_credentials",return_value=(self.config,"synthetic-token")) as credentials, \
             patch("site_cloudflare_admin.operation",return_value={"written":False}) as provider:
            with self.assertRaises(ValueError):execute(self.site.slug,False,expected_fingerprint="0"*64)
            credentials.assert_not_called();provider.assert_not_called();runtime.assert_not_called()
            self.assertEqual(execute(self.site.slug,False,expected_fingerprint=target.fingerprint),{"written":False})
            runtime.assert_called_once_with(target);provider.assert_called_once()
            self.assertFalse(provider.call_args.kwargs["apply"])


if __name__ == "__main__":
    unittest.main()
