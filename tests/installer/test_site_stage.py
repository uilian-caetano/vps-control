"""Staging and rollback preserve unrelated files and refuse tampering."""
from pathlib import Path
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_specs import SiteSpec  # noqa: E402
from site_stage import StageError, stage, unstage  # noqa: E402


class SiteStageTests(unittest.TestCase):
    def test_two_sites_and_verified_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            root.chmod(0o700)
            first = stage(root, SiteSpec("alpha", "alpha.test", local=True))
            second = stage(root, SiteSpec("beta", "beta.test", local=True))
            self.assertEqual(len(first["files"]), 3)
            self.assertEqual(len(second["files"]), 3)
            unstage(root, "alpha")
            self.assertFalse((root / "var/lib/vps-control-sites/alpha.json").exists())
            self.assertTrue((root / "var/lib/vps-control-sites/beta.json").exists())
            unstage(root, "beta")

    def test_collision_and_tamper_refuse_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            root.chmod(0o700)
            stage(root, SiteSpec("alpha", "alpha.test", local=True))
            with self.assertRaises(StageError):
                stage(root, SiteSpec("beta", "alpha.test", local=True))
            target = root / "srv/vps-control/sites/alpha/public/index.php"
            target.write_text("changed", encoding="utf-8")
            with self.assertRaises(StageError):
                unstage(root, "alpha")
            self.assertEqual(target.read_text(encoding="utf-8"), "changed")

    def test_existing_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            root.chmod(0o700)
            target = root / "etc/nginx/sites-available/vps-site-alpha.conf"
            target.parent.mkdir(parents=True)
            target.write_text("existing", encoding="utf-8")
            with self.assertRaises(StageError):
                stage(root, SiteSpec("alpha", "alpha.test", local=True))
            self.assertEqual(target.read_text(encoding="utf-8"), "existing")

    @unittest.skipUnless(os.name == "posix", "symlink de diretório no Linux")
    def test_symlink_parent_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            (root / "etc").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(StageError):
                stage(root, SiteSpec("alpha", "alpha.test", local=True))
            self.assertEqual(list(Path(outside).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
