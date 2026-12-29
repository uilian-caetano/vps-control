from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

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


if __name__ == "__main__":
    unittest.main()
