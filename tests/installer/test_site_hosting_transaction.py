"""Exercise guarded hosting transaction without touching services or live paths."""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_hosting_transaction import activate, TransactionError
from site_specs import SiteSpec


@unittest.skipUnless(os.name == "posix", "transacao POSIX Debian")
class HostingTransactionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.state = self.base / "private"
        self.state.mkdir(mode=0o700)
        self.nginx = self.base / "etc/nginx/sites-available/vps-site-alpha.conf"
        self.enabled = self.base / "etc/nginx/sites-enabled/vps-site-alpha.conf"
        self.pool = self.base / "etc/php/8.4/fpm/pool.d/vps-site-alpha.conf"
        for path in (self.nginx, self.enabled, self.pool):
            path.parent.mkdir(parents=True, exist_ok=True)
        self.other = self.nginx.with_name("unrelated.conf")
        self.other.write_text("untouched", encoding="utf-8")
        self.site = SiteSpec("alpha", "alpha.example.com")
        self.names = [self.site.domain, "www.alpha.example.com"]
        self.answers = {name: {"domain": name,
                               "A": {"status": "resolvido", "addresses": ["8.8.8.8"]},
                               "AAAA": {"status": "sem_registro", "addresses": []}}
                        for name in self.names}
        self.hooks = {name: Mock() for name in ("preflight", "syntax", "reload_services", "probe",
                                                 "mark_active", "restore_reserved", "probe_previous")}

    def run_activation(self):
        return activate(self.site, self.names, {"8.8.8.8"}, self.answers, set(),
                        base=self.base, state=self.state, **self.hooks)

    def status(self):
        return json.loads((self.state / "alpha.json").read_text())["status"]

    def test_success_and_no_duplicate_activation(self):
        self.run_activation()
        self.assertEqual(self.status(), "active")
        self.assertTrue(self.nginx.is_file() and self.pool.is_file() and self.enabled.is_symlink())
        self.assertEqual(os.readlink(self.enabled), str(self.nginx))
        self.hooks["mark_active"].assert_called_once()
        with self.assertRaisesRegex(TransactionError, "operacao anterior"):
            self.run_activation()
        self.assertEqual(self.other.read_text(), "untouched")

    def test_existing_destination_never_overwritten(self):
        self.pool.write_text("occupied")
        with self.assertRaisesRegex(TransactionError, "destino ocupado"):
            self.run_activation()
        self.assertEqual(self.pool.read_text(), "occupied")
        self.assertFalse(self.nginx.exists())
        self.hooks["reload_services"].assert_not_called()

    def test_syntax_failure_does_not_reload(self):
        self.hooks["syntax"].side_effect = [RuntimeError("syntax"), None]
        with self.assertRaisesRegex(TransactionError, "configuracoes restauradas"):
            self.run_activation()
        self.assertEqual(self.status(), "rolled_back")
        self.hooks["reload_services"].assert_not_called()
        self.assertFalse(self.nginx.exists() or self.pool.exists() or self.enabled.is_symlink())

    def test_probe_failure_reverts_only_created_files(self):
        self.hooks["probe"].side_effect = RuntimeError("probe")
        with self.assertRaisesRegex(TransactionError, "configuracoes restauradas"):
            self.run_activation()
        self.assertEqual(self.status(), "rolled_back")
        self.assertFalse(self.nginx.exists() or self.pool.exists() or self.enabled.is_symlink())
        self.assertEqual(self.other.read_text(), "untouched")
        self.assertEqual(self.hooks["reload_services"].call_count, 2)
        self.hooks["mark_active"].assert_not_called()
        self.hooks["probe_previous"].assert_called_once()

    def test_commit_failure_restores_reserved(self):
        self.hooks["mark_active"].side_effect = RuntimeError("database")
        with self.assertRaisesRegex(TransactionError, "configuracoes restauradas"):
            self.run_activation()
        self.hooks["restore_reserved"].assert_called_once()
        self.assertEqual(self.status(), "rolled_back")

    def test_tamper_keeps_all_files_for_review(self):
        def tamper(_candidate):
            self.pool.write_text("changed", encoding="utf-8")
            raise RuntimeError("probe")
        self.hooks["probe"].side_effect = tamper
        with self.assertRaisesRegex(TransactionError, "rollback falharam"):
            self.run_activation()
        self.assertEqual(self.status(), "review")
        self.assertEqual(self.pool.read_text(), "changed")
        self.assertTrue(self.nginx.exists() and self.enabled.is_symlink())
        self.hooks["mark_active"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
