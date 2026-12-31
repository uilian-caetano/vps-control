import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
if os.name=="posix":
    import panel_public_admin as admin
    import panel_public_renew_hook as hook


@unittest.skipUnless(os.name=="posix","adaptador Debian")
class AdminTests(unittest.TestCase):
    def test_nginx_config_section_exclusion(self):
        managed="# configuration file "+str(admin.ENABLED)+":\nserver { server_name panel.example.net; }\n"
        other="# configuration file /etc/nginx/sites-enabled/site.conf:\nserver { server_name site.example.net; }\n"
        self.assertEqual(admin.names_without_managed(other+managed,True),{"site.example.net"})
        self.assertEqual(admin.names_without_managed(other+managed,False),{"site.example.net","panel.example.net"})
        with self.assertRaises(RuntimeError):admin.names_without_managed(other,True)
        with self.assertRaises(RuntimeError):admin.names_without_managed(managed+managed,True)
        # A conflicting external name remains in the inventory.
        self.assertIn("panel.example.net",admin.names_without_managed(other.replace("site.example.net","panel.example.net")+managed,True))

    def test_hook_scope(self):
        settings={"domain":"panel.example.net"}
        self.assertTrue(hook.scope(settings,"/etc/letsencrypt/live/panel.example.net","panel.example.net"))
        self.assertFalse(hook.scope(settings,"/etc/letsencrypt/live/other.example.net","other.example.net"))
        with self.assertRaises(RuntimeError):
            hook.scope(settings,"/etc/letsencrypt/live/panel.example.net","panel.example.net other.example.net")

    def test_bound_ports(self):
        with patch.object(admin.hosting,"run") as run:
            run.return_value.stdout="LISTEN 0 128 0.0.0.0:80 0.0.0.0:*\nLISTEN 0 128 [::]:8443 [::]:*\n"
            self.assertEqual(admin.bound_ports(),{80,8443})
            run.return_value.stdout="bad output"
            with self.assertRaises(RuntimeError):admin.bound_ports()


if __name__=="__main__":
    unittest.main()
