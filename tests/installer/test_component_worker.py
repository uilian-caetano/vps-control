import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import component_worker as worker


@unittest.skipUnless(os.name=="posix","Debian file flags")
class ComponentWorkerTests(unittest.TestCase):
    def test_request_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"request"
            path.write_text("python")
            path.chmod(0o600)
            self.assertEqual(worker.read_request(path,os.geteuid()),"python")
            path.write_text("mariadb")
            self.assertEqual(worker.read_request(path,os.geteuid()),"mariadb")
            for payload in ("mysql","python\n","python;id"):
                path.write_text(payload)
                with self.assertRaises(RuntimeError):
                    worker.read_request(path,os.geteuid())
            path.unlink()
            path.symlink_to("/etc/passwd")
            with self.assertRaises(OSError):
                worker.read_request(path,os.geteuid())

    def test_plan_refuses_removal_and_upgrade(self):
        for text in ("Remv test", "Inst python3-venv [1] (2 Debian)"):
            with patch.object(worker,"run",side_effect=["",text]):
                with self.assertRaises(RuntimeError):
                    worker.plan()

    def test_prepared_runtime_no_apt(self):
        with patch.object(worker,"installed",return_value=True), patch.object(worker,"capacity") as capacity:
            worker.prepare(Path("/unused"))
            capacity.assert_not_called()

    def test_catalog_and_existing_paths(self):
        self.assertEqual(worker.CATALOG["mariadb"][0],("mariadb-server","php8.4-mysql"))
        self.assertEqual(worker.CATALOG["python"][0],("python3-venv","gunicorn","uvicorn"))
        self.assertEqual(worker.CATALOG["python"][1],("gunicorn.service","gunicorn.socket"))
        with patch.object(worker,"installed",return_value=False), patch.object(worker.os.path,"lexists",return_value=True):
            with self.assertRaises(RuntimeError):
                worker.check_fresh("mariadb")

    def test_atomic_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"status"
            worker.publish(path,"running")
            worker.publish(path,"prepared")
            self.assertEqual(path.read_text(),'{"status": "prepared"}')
            self.assertEqual(path.stat().st_mode & 0o777,0o644)


if __name__=="__main__":
    unittest.main()
