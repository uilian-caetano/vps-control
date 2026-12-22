import contextlib
import hashlib
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from installer.debian import prepare_agent as installer


class StageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "system"
        self.root.mkdir()
        self.destination = self.base / "review"

    def invoke(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = installer.main(["--target-root", str(self.root), *map(str, args)])
        return status, output.getvalue()

    def test_stage_matches_manifest_and_leaves_target_alone(self):
        status, _ = self.invoke("stage", self.destination)
        self.assertEqual(status, 0)
        self.assertEqual(list(self.root.iterdir()), [])
        manifest = json.loads((self.destination / "manifest.json").read_bytes())
        self.assertEqual(set(manifest), set(installer.FILES))
        for destination, source in installer.FILES.items():
            data = (installer.REPO / source).read_bytes()
            target = self.destination / destination
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(manifest[destination]["sha256"], hashlib.sha256(data).hexdigest())
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)

    def test_existing_file_blocks_all_staging_and_is_preserved(self):
        unit = self.root / "etc/systemd/system/vps-control-agent.socket"
        unit.parent.mkdir(parents=True)
        unit.write_bytes(b"existing administrator configuration")
        status, output = self.invoke("stage", self.destination)
        self.assertEqual(status, 1)
        self.assertIn("vps-control-agent.socket", output)
        self.assertEqual(unit.read_bytes(), b"existing administrator configuration")
        self.assertFalse(self.destination.exists())

    def test_existing_staging_directory_is_not_changed(self):
        self.destination.mkdir()
        existing = self.destination / "existing.conf"
        existing.write_bytes(b"owner configuration")
        self.assertEqual(self.invoke("stage", self.destination)[0], 1)
        self.assertEqual(list(self.destination.iterdir()), [existing])
        self.assertEqual(existing.read_bytes(), b"owner configuration")

    def test_detects_service_account_and_vendor_drop_in(self):
        user_db = self.root / "etc/passwd"
        user_db.parent.mkdir()
        user_db.write_text("vps-control-panel:x:887:887::/:/usr/sbin/nologin\n", encoding="utf-8")
        drop_in = self.root / "usr/lib/systemd/system/vps-control-agent.service.d"
        drop_in.mkdir(parents=True)
        status, output = self.invoke("check")
        self.assertEqual(status, 1)
        self.assertIn("vps-control-panel", output)
        self.assertIn("vps-control-agent.service.d", output)

    @unittest.skipUnless(os.name == "posix", "requires POSIX symlinks")
    def test_dangling_override_and_symlink_ancestor_are_conflicts(self):
        socket_path = self.root / "etc/systemd/system/vps-control-agent.socket"
        socket_path.parent.mkdir(parents=True)
        socket_path.symlink_to("missing")
        (self.root / "opt").symlink_to(self.base / "absent", target_is_directory=True)
        status, output = self.invoke("check")
        self.assertEqual(status, 1)
        self.assertIn("vps-control-agent.socket", output)
        self.assertIn("BLOQUEIO /opt", output)

    def test_partial_stage_is_removed_if_file_creation_fails(self):
        original = Path.open

        def fail_last(path, *args, **kwargs):
            if path == self.destination / "manifest.json":
                raise OSError("simulated write failure")
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", fail_last):
            self.assertEqual(self.invoke("stage", self.destination)[0], 1)
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
