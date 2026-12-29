"""Cloudflare client tests: synthetic responses only; no live credentials or writes."""
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_cloudflare import Cloudflare, CloudflareError
from site_specs import SiteSpec


class CloudflareTests(unittest.TestCase):
    def setUp(self):
        self.client = Cloudflare("x" * 40, "a" * 32, "example.net")
        self.site = SiteSpec("demo", "qa.example.net")
        self.ips = {"8.8.8.8"}
        self.records = []
        self.calls = []

    def fake(self, method, suffix, query=None, body=None):
        self.calls.append((method, suffix))
        if suffix == "":
            return {"result": {"id": "a" * 32, "name": "example.net", "status": "active"}}
        if method == "GET":
            return {"result": self.records.copy(), "result_info": {
                "total_count": len(self.records), "total_pages": int(bool(self.records))}}
        value = {**body, "id": "b" * 32}
        self.records.append(value)
        return {"result": value}

    def test_create_confirmed_and_idempotent(self):
        with patch.object(self.client, "_request", side_effect=self.fake):
            with self.assertRaises(ValueError):
                self.client.create_missing(self.site, self.ips)
            self.assertEqual(len(self.calls), 0)
            self.assertEqual(len(self.client.plan(self.site, self.ips)), 1)
            self.assertEqual(self.client.create_missing(self.site, self.ips, confirm=True), ["b" * 32])
            self.assertEqual(self.client.create_missing(self.site, self.ips, confirm=True), [])
        self.assertEqual(self.calls.count(("POST", "/dns_records")), 1)

    def test_ownership_callback_only_new_and_verified(self):
        proofs=[]
        with patch.object(self.client,"_request",side_effect=self.fake):
            self.client.create_missing(self.site,self.ips,confirm=True,on_created=proofs.append)
            self.client.create_missing(self.site,self.ips,confirm=True,on_created=proofs.append)
        self.assertEqual(len(proofs),1)
        self.assertEqual(proofs[0]["id"],"b"*32)
        self.assertEqual(proofs[0]["zone_id"],"a"*32)
        self.assertEqual(proofs[0]["name"],self.site.domain)

    def test_conflicts_are_never_overwritten(self):
        for record in [
            {"type": "A", "name": self.site.domain, "content": "1.1.1.1", "proxied": False},
            {"type": "A", "name": self.site.domain, "content": "8.8.8.8", "proxied": True},
            {"type": "CNAME", "name": self.site.domain, "content": "other.example.net"},
        ]:
            self.records = [record]
            with patch.object(self.client, "_request", side_effect=self.fake):
                with self.assertRaises(CloudflareError):
                    self.client.create_missing(self.site, self.ips, confirm=True)
        self.assertNotIn(("POST", "/dns_records"), self.calls)

    def test_scope_and_origin_validation(self):
        with patch.object(self.client, "_request", side_effect=self.fake):
            with self.assertRaises(ValueError):
                self.client.plan(self.site, {"127.0.0.1"})
            with self.assertRaises(ValueError):
                self.client.plan(SiteSpec("demo", "notexample.net"), self.ips)
            with self.assertRaises(ValueError):
                self.client.plan(SiteSpec("demo", "demo.test", local=True), self.ips)
        self.assertNotIn(("POST", "/dns_records"), self.calls)

    def test_incomplete_inventory_refused(self):
        with patch.object(self.client, "_request", return_value={"result": [], "result_info": {
            "total_count": 101, "total_pages": 2}}):
            with self.assertRaises(CloudflareError):
                self.client.records(self.site.domain)

    def test_fixed_origin_and_error_does_not_leak_token(self):
        connection = MagicMock()
        response = connection.getresponse.return_value
        response.status = 302
        response.read.return_value = json.dumps({"token": "x" * 40}).encode()
        with patch("site_cloudflare.http.client.HTTPSConnection", return_value=connection) as connect:
            with self.assertRaises(CloudflareError) as raised:
                self.client.verify_zone()
        self.assertNotIn("x" * 40, str(raised.exception))
        self.assertEqual(connect.call_args.args[:2], ("api.cloudflare.com", 443))
        self.assertEqual(connection.request.call_count, 1)
        connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
