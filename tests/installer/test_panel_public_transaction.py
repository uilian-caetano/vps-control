from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from panel_public_plan import plan
from panel_public_transaction import activate
from site_hosting_transaction import TransactionError
from site_hosting_tls_transaction import read_record


@unittest.skipUnless(os.name=="posix","permissoes Debian")
class TransactionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name);self.state=self.base/"state";self.state.mkdir(mode=0o700)
        for relative in ("etc/nginx/sites-available","etc/nginx/sites-enabled"):
            (self.base/relative).mkdir(parents=True)
        dns={"domain":"panel.example.net","A":{"status":"resolvido","addresses":["8.8.8.8"]},
             "AAAA":{"status":"sem_registro","addresses":[]}}
        self.candidate=plan("panel.example.net",8443,{"8.8.8.8"},dns,set(),set(),allow_public=True)
        self.config=self.base/self.candidate["nginx_file"]
        self.link=self.base/"etc/nginx/sites-enabled"/self.config.name
        self.hooks={key:Mock() for key in ("preflight","prepare_challenge","syntax","reload_nginx",
                                    "probe_http","issue","verify_certificate","probe_https","probe_previous")}
        self.hooks["certificate_exists"]=Mock(return_value=False)

    def invoke(self):
        return activate(self.candidate,base=self.base,state=self.state,**self.hooks)

    def test_activation_and_idempotence(self):
        self.assertEqual(self.invoke(),"activated")
        self.assertEqual(self.config.read_text(),self.candidate["config"])
        self.assertTrue(self.link.is_symlink())
        self.assertEqual(self.invoke(),"already_active")
        self.hooks["issue"].assert_called_once()

    def test_existing_certificate_is_not_reissued(self):
        self.hooks["certificate_exists"].return_value=True
        self.assertEqual(self.invoke(),"activated")
        self.hooks["verify_certificate"].assert_called_once()
        self.hooks["issue"].assert_not_called()

    def test_failed_https_rolls_back_only_created_files(self):
        unrelated=self.config.parent/"unrelated.conf";unrelated.write_text("keep")
        self.hooks["probe_https"].side_effect=RuntimeError("probe failed")
        with self.assertRaises(TransactionError):self.invoke()
        self.assertFalse(self.config.exists());self.assertFalse(self.link.is_symlink())
        self.assertEqual(unrelated.read_text(),"keep")
        self.assertEqual(read_record(self.state/"panel.json")["status"],"rolled_back")
        self.hooks["probe_previous"].assert_called_once()
        with self.assertRaises(TransactionError):self.invoke()

    def test_external_config_refused(self):
        self.config.write_text("unmanaged")
        with self.assertRaises(TransactionError):self.invoke()
        self.assertEqual(self.config.read_text(),"unmanaged")
        self.hooks["issue"].assert_not_called()

    def test_modified_config_preserved_on_error(self):
        def mutate(value):
            self.config.write_text("external")
            raise RuntimeError("probe")
        self.hooks["probe_https"].side_effect=mutate
        with self.assertRaises(TransactionError):self.invoke()
        self.assertEqual(self.config.read_text(),"external")
        self.assertEqual(read_record(self.state/"panel.json")["status"],"review")


if __name__=="__main__":
    unittest.main()
