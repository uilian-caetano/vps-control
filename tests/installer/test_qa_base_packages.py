"""Reject simulated APT removals and changes to protected services."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
from qa_base_packages import validate_simulation  # noqa: E402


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


if __name__ == '__main__':
    unittest.main()
