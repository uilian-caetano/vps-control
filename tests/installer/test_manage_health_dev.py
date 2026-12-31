"""Regression for the systemd state after a successful rollback."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    'manage_health_dev', Path(__file__).resolve().parents[2] / 'installer/debian/manage_health_dev.py'
)
MODULE = importlib.util.module_from_spec(SPEC)
with patch.dict(sys.modules, {'pwd': SimpleNamespace()}):
    SPEC.loader.exec_module(MODULE)


class TimerStateTests(TestCase):
    def test_disabled_exit_one_is_expected(self):
        with patch.object(MODULE.subprocess, 'run', return_value=SimpleNamespace(returncode=1, stdout='disabled\n')):
            self.assertTrue(MODULE.timer_disabled())

    def test_enabled_is_rejected(self):
        with patch.object(MODULE.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='enabled\n')):
            self.assertFalse(MODULE.timer_disabled())

    def test_unknown_state_is_rejected(self):
        with patch.object(MODULE.subprocess, 'run', return_value=SimpleNamespace(returncode=4, stdout='unknown\n')):
            self.assertFalse(MODULE.timer_disabled())
