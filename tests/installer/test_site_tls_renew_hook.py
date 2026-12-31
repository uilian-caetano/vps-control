import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))


@unittest.skipUnless(os.name=="posix","adapter Debian")
class RenewalHookTests(unittest.TestCase):
    def test_lineage_scope(self):
        import site_tls_renew_hook as hook
        self.assertEqual(hook.managed_slug("/etc/letsencrypt/live/vps-control-demo"),"demo")
        for value in (None,"/etc/letsencrypt/live/qa.example.net",
                      "/tmp/vps-control-demo","/etc/letsencrypt/live/vps-control-demo/../x",
                      "/etc/letsencrypt/live/vps-control-demo/"):
            self.assertIsNone(hook.managed_slug(value))
        with patch.object(hook,"active") as active:
            self.assertEqual(hook.renewed("/etc/letsencrypt/live/other", "other.example.net"),"unmanaged")
            active.assert_not_called()

    def test_preparing_does_not_reenter_maintenance_lock(self):
        import site_tls_renew_hook as hook
        with patch.object(hook.os,"geteuid",return_value=0), patch.object(hook,"root_dir"), \
             patch.object(hook,"read_record",return_value={"status":"preparing"}), \
             patch.object(hook.os,"open") as lock:
            self.assertEqual(hook.renewed("/etc/letsencrypt/live/vps-control-demo","site.example.net"),
                             "activation_in_progress")
            lock.assert_not_called()


if __name__=="__main__":
    unittest.main()
