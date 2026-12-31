import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_hosting_tls_transaction import enable
from site_hosting_transaction import digest, TransactionError
from site_hosting_tls_plan import plan
from site_specs import SiteSpec


@unittest.skipUnless(os.name == "posix", "permissoes e locks POSIX")
class HostingTlsTransactionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = self.root / "state"
        self.state.mkdir(mode=0o700)
        site=SiteSpec("demo","site.example.net")
        dns={site.domain:{"domain":site.domain,"A":{"status":"resolvido","addresses":["8.8.8.8"]},
                          "AAAA":{"status":"sem_registro","addresses":[]}}}
        self.c=plan(site,[site.domain],{"8.8.8.8"},dns,set())
        self.config=self.root/self.c["nginx_file"]
        self.config.parent.mkdir(parents=True)
        self.enabled=self.root/"etc/nginx/sites-enabled"/self.config.name
        self.enabled.parent.mkdir()
        self.config.write_text(self.c["original"])
        self.config.chmod(0o644)
        self.enabled.symlink_to(self.config)
        record={"slug":site.slug,"domains":[site.domain],"status":"active",
                "enabled":str(self.enabled.relative_to(self.root)),
                "files":{self.c["nginx_file"]:digest(self.c["original"].encode())}}
        self.http=self.state/"demo.json"
        self.http.write_text(json.dumps(record))
        self.http.chmod(0o600)
        self.hooks={name:Mock() for name in ("preflight","prepare_challenge","syntax","reload_nginx",
                    "probe_http","issue","verify_certificate","probe_https")}

    def invoke(self,**kw):
        return enable(self.c,base=self.root,state=self.state,**self.hooks,**kw)

    def test_activate_and_idempotent(self):
        self.assertEqual(self.invoke(),"activated")
        self.assertEqual(self.config.read_text(),self.c["https"])
        self.assertEqual(self.invoke(),"already_active")
        self.hooks["issue"].assert_called_once()
        self.assertEqual(json.loads(self.http.read_text())["status"],"active")

    def test_adopt_canonical_https_without_issuing(self):
        self.config.write_text(self.c["https"])
        self.assertEqual(self.invoke(),"adopted")
        self.hooks["issue"].assert_not_called()
        self.hooks["probe_https"].assert_called_once_with(self.c)

    def test_failed_issue_restores_http_and_never_retries(self):
        self.hooks["issue"].side_effect=RuntimeError("failed")
        with self.assertRaises(TransactionError):
            self.invoke()
        self.assertEqual(self.config.read_text(),self.c["original"])
        self.assertEqual(json.loads((self.state/"tls-demo.json").read_text())["status"],"review")
        with self.assertRaises(TransactionError):
            self.invoke()
        with self.assertRaises(TransactionError):self.invoke(retry=True)
        self.hooks["issue"].assert_called_once()

    def test_preissue_failure_explicit_retry(self):
        self.hooks["probe_http"].side_effect=RuntimeError("failed")
        with self.assertRaises(TransactionError):self.invoke()
        self.assertEqual(json.loads((self.state/"tls-demo.json").read_text())["status"],"rolled_back")
        self.hooks["issue"].assert_not_called()
        self.hooks["probe_http"].side_effect=None
        with self.assertRaises(TransactionError):self.invoke()
        self.assertEqual(self.invoke(retry=True),"activated")
        self.hooks["issue"].assert_called_once()
        self.assertEqual(len(list((self.state/"rollback-history").glob("*.json"))),1)

    def test_verified_certificate_retry_never_reissues(self):
        self.hooks["probe_https"].side_effect=RuntimeError("failed")
        with self.assertRaises(TransactionError):self.invoke()
        self.assertEqual(json.loads((self.state/"tls-demo.json").read_text())["status"],"rolled_back_certificate")
        self.hooks["probe_https"].side_effect=None
        self.assertEqual(self.invoke(retry=True),"activated")
        self.hooks["issue"].assert_called_once()

    def test_changed_http_refused_before_write(self):
        self.config.write_text("unmanaged")
        with self.assertRaises(TransactionError):
            self.invoke()
        self.assertEqual(self.config.read_text(),"unmanaged")
        self.hooks["issue"].assert_not_called()

    def test_https_probe_failure_rolls_back(self):
        self.hooks["probe_https"].side_effect=RuntimeError("failed")
        with self.assertRaises(TransactionError):
            self.invoke()
        self.assertEqual(self.config.read_text(),self.c["original"])


if __name__ == "__main__":
    unittest.main()
