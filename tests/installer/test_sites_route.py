import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('route', ROOT / 'installer/debian/enable_sites_route_dev.py')
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


class SitesRouteTests(unittest.TestCase):
    def test_only_existing_panel_location_is_extended(self):
        template = (ROOT / 'installer/templates/vps-control-panel.nginx.conf').read_text()
        template = template.replace('@PANEL_HTTP_PORT@', '18443')
        template = template.replace('@PANEL_PUBLIC@', '/opt/vps-control-panel/src/public')
        template = template.replace('@PANEL_FPM_SOCKET@', '/run/vps-control-panel-fpm/panel.sock')
        template = template.replace('listen 127.0.0.1:18443;', 'listen 127.0.0.1:18443 ssl;')
        expected = template.encode()
        old = expected.replace(route.NEW, route.OLD)
        self.assertEqual(route.patched(old), expected)
        with self.assertRaises(RuntimeError):
            route.patched(old.replace(b'client_max_body_size 4k', b'client_max_body_size 8k'))


if __name__ == '__main__':
    unittest.main()
