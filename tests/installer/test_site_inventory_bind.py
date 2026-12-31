import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "installer/debian/bind_site_inventory.py"
spec = importlib.util.spec_from_file_location("bind_site_inventory", SOURCE)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class InventoryBindTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.database = Path(self.temporary.name) / "panel.sqlite3"
        with sqlite3.connect(self.database) as db:
            db.execute(f"PRAGMA application_id={bridge.APPLICATION_ID}")
            db.execute("PRAGMA user_version=5")
            db.execute("CREATE TABLE sites (id INTEGER PRIMARY KEY, slug TEXT, primary_domain TEXT, "
                       "local_only INTEGER, state TEXT)")
            db.execute("CREATE TABLE site_domains (site_id INTEGER, domain TEXT)")
            db.execute("INSERT INTO sites VALUES (1, 'fase4a', 'fase4a.test', 1, 'draft')")
            db.execute("INSERT INTO site_domains VALUES (1, 'fase4a.test')")

    def state(self):
        with sqlite3.connect(self.database) as db:
            return db.execute("SELECT state FROM sites WHERE id = 1").fetchone()[0]

    def test_matching_draft_is_reserved(self):
        with mock.patch.object(bridge, "safe_database"), mock.patch.object(bridge.os, "geteuid", return_value=986), \
             mock.patch.object(bridge.pwd, "getpwnam") as account:
            account.return_value.pw_uid = 986
            bridge.commit(self.database, "fase4a", "fase4a.test")
        self.assertEqual(self.state(), "reserved")

    def test_domain_mismatch_is_rejected_without_mutation(self):
        with mock.patch.object(bridge, "safe_database"), mock.patch.object(bridge.os, "geteuid", return_value=986), \
             mock.patch.object(bridge.pwd, "getpwnam") as account:
            account.return_value.pw_uid = 986
            with self.assertRaisesRegex(RuntimeError, "rascunho mudou"):
                bridge.commit(self.database, "fase4a", "other.test")
        self.assertEqual(self.state(), "draft")

    def test_public_draft_requires_explicit_reservation(self):
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE sites SET primary_domain='alpha.example.com', local_only=0")
            db.execute("UPDATE site_domains SET domain='alpha.example.com'")
            db.execute("INSERT INTO site_domains VALUES (1, 'www.alpha.example.com')")
        with self.assertRaises(RuntimeError):
            bridge.draft(self.database, "fase4a")
        site, state = bridge.draft(self.database, "fase4a", allow_public=True)
        self.assertEqual((site.domain, site.local, state), ("alpha.example.com", False, "draft"))
        with mock.patch.object(bridge, "safe_database"), mock.patch.object(bridge.os, "geteuid", return_value=986), \
             mock.patch.object(bridge.pwd, "getpwnam") as account:
            account.return_value.pw_uid = 986
            with self.assertRaises(RuntimeError):
                bridge.commit(self.database, "fase4a", site.domain)
            self.assertEqual(self.state(), "draft")
            bridge.commit(self.database, "fase4a", site.domain, local=False)
        self.assertEqual(self.state(), "reserved")

    def test_public_alias_with_reserved_tld_is_rejected(self):
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE sites SET primary_domain='alpha.example.com', local_only=0")
            db.execute("UPDATE site_domains SET domain='alpha.example.com'")
            db.execute("INSERT INTO site_domains VALUES (1, 'bad.test')")
        with self.assertRaises(ValueError):
            bridge.draft(self.database, "fase4a", allow_public=True)
        with mock.patch.object(bridge, "safe_database"), mock.patch.object(bridge.os, "geteuid", return_value=986), \
             mock.patch.object(bridge.pwd, "getpwnam") as account:
            account.return_value.pw_uid = 986
            with self.assertRaises(ValueError):
                bridge.commit(self.database, "fase4a", "alpha.example.com", local=False)
        self.assertEqual(self.state(), "draft")

    def test_reserved_without_manifest_does_not_install(self):
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE sites SET state='reserved'")
        with mock.patch.object(bridge, "safe_database"), mock.patch.object(bridge.os, "geteuid", return_value=0), \
             mock.patch.object(bridge, "state_lock", return_value=0), \
             mock.patch.object(bridge.os.path, "lexists", return_value=False), \
             mock.patch.object(bridge.os, "close"), mock.patch.object(bridge, "install") as install:
            with self.assertRaisesRegex(RuntimeError, "reserva sem manifesto"):
                bridge.reserve(self.database, "fase4a")
            install.assert_not_called()
        self.assertEqual(self.state(), "reserved")

    def test_foreign_database_is_rejected(self):
        with sqlite3.connect(self.database) as db:
            db.execute("PRAGMA application_id=0")
        with self.assertRaisesRegex(RuntimeError, "esquema ou integridade"):
            bridge.draft(self.database, "fase4a")

    def test_manifest_mismatch_never_updates_inventory(self):
        with mock.patch.object(bridge.os, "geteuid", return_value=0), \
             mock.patch.object(bridge, "safe_database"), \
             mock.patch.object(bridge, "state_lock", return_value=0), \
             mock.patch.object(bridge, "read_manifest", return_value={"slug": "fase4a", "domain": "wrong.test"}), \
             mock.patch.object(bridge, "verify", side_effect=RuntimeError("Site divergente")), \
             mock.patch.object(bridge.subprocess, "run") as run, \
             mock.patch.object(bridge.os, "close"):
            with self.assertRaisesRegex(RuntimeError, "Site divergente"):
                bridge.bind(self.database, "fase4a")
            run.assert_not_called()
        self.assertEqual(self.state(), "draft")


if __name__ == "__main__":
    unittest.main()
