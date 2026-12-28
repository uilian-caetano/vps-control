import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
import python_worker as worker

class Activation(unittest.TestCase):
    def test_invalid_identifier(self):
        for slug in ("../etc", "x;id", [], "a/b"):
            with self.assertRaises(ValueError):
                worker.activate(slug)

    @unittest.skipUnless(getattr(os,"geteuid",lambda:1)()==0,"Debian root descartável")
    def test_registered_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            registry=root/"registry"
            units=root/"units"
            registry.mkdir(mode=0o700)
            units.mkdir(mode=0o755)
            definitions={"vps-python-sample.socket":"socket","vps-python-sample.service":"service"}
            for name,content in definitions.items():
                (units/name).write_text(content)
            manifest=registry/"sample.json"
            manifest.write_text(json.dumps({"phase":"active","units":definitions}))
            manifest.chmod(0o600)
            with patch.object(worker,"REGISTRY",registry),patch.object(worker,"UNITS",units),patch.object(worker.subprocess,"run") as run:
                worker.activate("sample")
                self.assertEqual(run.call_count,2)
                run.reset_mock()
                (units/"vps-python-sample.service").write_text("changed")
                with self.assertRaises(ValueError):
                    worker.activate("sample")
                run.assert_not_called()

if __name__=="__main__":
    unittest.main()
