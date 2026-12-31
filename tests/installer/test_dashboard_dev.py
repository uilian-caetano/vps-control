"""Exercise real file mutations in a disposable tree, without a system manager."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch


class Deployment(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[2]
        spec = importlib.util.spec_from_file_location("dashboard", root/"installer/debian/manage_dashboard_dev.py")
        m = self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        m.APP = base/"app"
        m.UNITS = base/"units"
        m.STATE = base/"state"
        m.BACKUP = base/"backup"
        m.ROUTE = m.APP/"src/routes/auth.php"
        for directory in ("database", "src/app", "src/resources", "src/routes"):
            (m.APP/directory).mkdir(parents=True)
        m.UNITS.mkdir()
        m.ROUTE.write_bytes(b"old")
        m.ORIGINAL = hashlib.sha256(b"old").hexdigest()
        (m.APP/"src/resources/qrcode.js").write_bytes((root/"src/resources/qrcode.js").read_bytes())
        m.trusted = Mock()
        m.run = Mock(side_effect=lambda *a: str(m.UNITS/a[-1]) if "FragmentPath" in a else "")
        m.verify_panel = Mock()
        m.ready = Mock()
        m.snapshot = Mock(return_value=())
        sleep = patch("time.sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def test_install_rollback_resume(self):
        m = self.m
        m.deploy("install")
        self.assertEqual(m.ROUTE.read_bytes(), (m.SOURCE/"src/routes/auth.php").read_bytes())
        m.deploy("rollback")
        self.assertEqual(m.ROUTE.read_bytes(), b"old")
        m.deploy("reactivate")
        self.assertEqual(m.ready.call_count, 2)

    def test_missing_library(self):
        m = self.m
        library = m.APP/"src/resources/qrcode.js"
        library.unlink()
        m.LEGACY = m.ORIGINAL
        m.ORIGINAL = "other"
        self.test_install_rollback_resume()
        self.assertEqual(m.digest(library), m.QR)

    def test_unknown_route_without_library(self):
        m = self.m
        library = m.APP/"src/resources/qrcode.js"
        library.unlink()
        m.ROUTE.write_bytes(b"custom")
        with self.assertRaises(RuntimeError):
            m.deploy("install")
        self.assertFalse(library.exists())
        self.assertFalse(m.BACKUP.exists())

    def test_local_library_preserved(self):
        m = self.m
        library = m.APP/"src/resources/qrcode.js"
        library.write_bytes(b"custom")
        with self.assertRaises(RuntimeError):
            m.deploy("install")
        self.assertEqual(library.read_bytes(), b"custom")

    def test_conflict_preserved(self):
        m = self.m
        (m.UNITS/m.SERVICE).write_bytes(b"local")
        with self.assertRaises(RuntimeError):
            m.deploy("install")
        self.assertFalse(m.BACKUP.exists())
        self.assertEqual((m.UNITS/m.SERVICE).read_bytes(), b"local")

    def test_failed_verification(self):
        m = self.m
        m.verify_panel.side_effect = [None, RuntimeError("offline")]
        with self.assertRaises(RuntimeError):
            m.deploy("install")
        self.assertEqual(m.ROUTE.read_bytes(), b"old")
        m.run.assert_any_call(m.SYSTEMCTL, "disable", "--now", m.TIMER)

    def test_no_samples(self):
        m = self.m
        m.ready.side_effect = RuntimeError("timeout")
        with self.assertRaises(RuntimeError):
            m.deploy("install")
        self.assertEqual(m.ROUTE.read_bytes(), b"old")
        self.assertEqual((m.BACKUP/"auth.php").read_bytes(), b"old")
