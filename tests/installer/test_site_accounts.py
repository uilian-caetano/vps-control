"""Account and directory policy is derived from a validated site."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_accounts import directories, sysusers_line  # noqa: E402
from site_specs import SiteSpec  # noqa: E402


class AccountPolicyTests(unittest.TestCase):
    def test_identity_is_disabled_and_scoped(self):
        site = SiteSpec("alpha", "alpha.test", local=True)
        self.assertEqual(sysusers_line(site),
                         'u vps-site-alpha - "VPS Control site alpha" /nonexistent /usr/sbin/nologin\n')

    def test_public_tree_access(self):
        entries = directories(SiteSpec("alpha", "alpha.test", local=True))
        self.assertEqual([(e.path, e.owner, e.group, e.mode) for e in entries[-2:]], [
            ("/srv/vps-control/sites/alpha", "vps-site-alpha", "www-data", 0o750),
            ("/srv/vps-control/sites/alpha/public", "vps-site-alpha", "www-data", 0o750),
        ])
        self.assertEqual(entries[1].mode, 0o711)

    def test_unvalidated_object_rejected(self):
        with self.assertRaises(ValueError):
            sysusers_line("alpha")
        with self.assertRaises(ValueError):
            directories("alpha")


if __name__ == "__main__":
    unittest.main()
