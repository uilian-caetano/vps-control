"""Check the fixed local TLS configuration and guarded transitions."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock


SOURCE = Path(__file__).resolve().parents[2] / 'installer/debian/activate_site_tls_dev.py'
spec = importlib.util.spec_from_file_location('activate_site_tls_dev', SOURCE)
tls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tls)


class SiteTLSTests(unittest.TestCase):
    def test_config_is_local_and_has_fixed_certificate(self):
        config = tls.tls_config()
        self.assertEqual(config.count('listen 127.0.0.1:8080;'), 1)
        self.assertEqual(config.count('listen 127.0.0.1:8444 ssl;'), 1)
        self.assertEqual(config.count('server_name fase4a.test;'), 2)
        self.assertNotIn('listen 0.0.0.0', config)
        self.assertIn('ssl_certificate /etc/vps-control-sites/tls/fase4a/site.crt;', config)
        self.assertIn('ssl_certificate_key /etc/vps-control-sites/tls/fase4a/site.key;', config)

    def test_install_refuses_changed_http_config_before_any_write(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / 'site.conf'
            config.write_text('other site')
            with mock.patch.object(tls, 'NGINX', config), mock.patch.object(tls, 'prerequisites'), \
                 mock.patch.object(tls, 'replace_config') as replace:
                with self.assertRaisesRegex(RuntimeError, 'arquivo de site alterado'):
                    tls.install()
                replace.assert_not_called()

    def test_rollback_refuses_changed_tls_config_before_any_write(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / 'site.conf'
            config.write_text('other site')
            with mock.patch.object(tls, 'NGINX', config), mock.patch.object(tls, 'prerequisites'), \
                 mock.patch.object(tls, 'backup_data'), mock.patch.object(tls, 'replace_config') as replace:
                with self.assertRaisesRegex(RuntimeError, 'arquivo de site alterado'):
                    tls.rollback()
                replace.assert_not_called()


if __name__ == '__main__':
    unittest.main()
