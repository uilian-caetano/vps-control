import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
class BootstrapTests(unittest.TestCase):
    def test_unit_independent_and_conditioned(self):
        from install_github_qa_updater import NAMES
        root=Path(__file__).resolve().parents[2];service=(root/"installer/templates"/NAMES[0]).read_text();timer=(root/"installer/templates"/NAMES[1]).read_text()
        self.assertIn("ConditionPathExistsGlob=/var/lib/vps-control-agent-jobs/*.qa-request",service)
        self.assertIn("NoNewPrivileges=yes",service);self.assertIn("OnUnitInactiveSec=20s",timer)
        panel=(root/"installer/debian/install_panel_dev.py").read_text();self.assertNotIn('"vps-control-qa-updater"',panel)
