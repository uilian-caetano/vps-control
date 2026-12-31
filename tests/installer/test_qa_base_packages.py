"""Reject simulated APT removals and changes to protected services."""

from pathlib import Path
import sys
from unittest import mock
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
import qa_base_packages as base  # noqa: E402

validate_simulation = base.validate_simulation


class AptPlanTests(unittest.TestCase):
    def test_accepts_base_dependencies(self):
        self.assertEqual(validate_simulation('Inst php8.4-cli (8.4.16 Debian)\nInst sqlite3 (3.46 Debian)'),
                         (('Inst', 'php8.4-cli'), ('Inst', 'sqlite3')))

    def test_rejects_removal(self):
        with self.assertRaises(ValueError):
            validate_simulation('Remv openssh-server [1:9.2]')

    def test_rejects_protected_upgrade_or_daemon(self):
        for package in ('openssh-server', 'nginx', 'php8.4-fpm', 'certbot', 'systemd', 'nftables'):
            with self.subTest(package=package), self.assertRaises(ValueError):
                validate_simulation('Inst ' + package + ' (1.0 Debian)')

    def test_resume_refuses_changed_ssh_before_apt(self):
        record = {'ssh_sha256': 'a' * 64}
        with mock.patch.object(base, 'common_checks'), mock.patch.object(base, 'read_manifest', return_value=record), \
             mock.patch.object(base, 'sha', return_value='b' * 64), \
             mock.patch.object(base, 'simulate') as simulate, mock.patch.object(base, 'apply_packages') as apply:
            with self.assertRaisesRegex(RuntimeError, 'SSH alterada'):
                base.resume(True)
            simulate.assert_not_called()
            apply.assert_not_called()

    def test_resume_checks_plan_before_apt(self):
        record = {'ssh_sha256': 'a' * 64}
        with mock.patch.object(base, 'common_checks'), mock.patch.object(base, 'read_manifest', return_value=record), \
             mock.patch.object(base, 'sha', return_value='a' * 64), \
             mock.patch.object(base, 'simulate', side_effect=ValueError('plano inseguro')), \
             mock.patch.object(base, 'apply_packages') as apply:
            with self.assertRaisesRegex(ValueError, 'plano inseguro'):
                base.resume(True)
            apply.assert_not_called()


if __name__ == '__main__':
    unittest.main()
