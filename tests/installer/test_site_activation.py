import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'installer/debian/activate_site_dev.py'
spec = importlib.util.spec_from_file_location('activate_site_dev', SOURCE)
activation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(activation)


@unittest.skipUnless(getattr(os, "geteuid", lambda: -1)() == 0, "fchown real no container Debian da Fase 04")
class SiteActivationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        available = root / 'nginx-available' / 'site.conf'
        available.parent.mkdir()
        enabled = root / 'nginx-enabled' / 'site.conf'
        enabled.parent.mkdir()
        pool = root / 'fpm-pool' / 'site.conf'
        pool.parent.mkdir()
        index = root / 'public' / 'index.php'
        index.parent.mkdir()
        for name, value in {'BACKUP': root / 'backup', 'NGINX_AVAILABLE': available,
                            'NGINX_ENABLED': enabled, 'POOL': pool, 'INDEX': index}.items():
            self.enterContext(mock.patch.object(activation, name, value))
        self.current_state = 'reserved'
        self.enterContext(mock.patch.object(activation, 'state', side_effect=lambda: self.current_state))
        self.enterContext(mock.patch.object(activation, 'account'))
        self.enterContext(mock.patch.object(activation, 'services'))
        self.enterContext(mock.patch.object(activation, 'syntax'))
        self.enterContext(mock.patch.object(activation, 'systemctl'))
        self.enterContext(mock.patch.object(activation, 'probe'))
        self.enterContext(mock.patch.object(activation.bridge, 'safe_database'))
        self.enterContext(mock.patch.object(activation.pwd, 'getpwnam',
                                          return_value=SimpleNamespace(pw_uid=0, pw_gid=0)))
        self.enterContext(mock.patch.object(activation, 'transition', side_effect=self.transition))

    def transition(self, action):
        if action == 'activate' and self.current_state == 'reserved':
            self.current_state = 'active'
        elif action == 'deactivate' and self.current_state == 'active':
            self.current_state = 'reserved'
        else:
            raise RuntimeError('transição inesperada')

    def test_install_and_rollback_preserve_site_content(self):
        activation.install()
        self.assertEqual(self.current_state, 'active')
        self.assertTrue(activation.NGINX_ENABLED.is_symlink())
        self.assertTrue(activation.POOL.is_file())
        activation.rollback()
        self.assertEqual(self.current_state, 'reserved')
        self.assertFalse(activation.NGINX_ENABLED.exists())
        self.assertFalse(activation.POOL.exists())
        self.assertTrue(activation.INDEX.is_file())

    def test_rollback_refuses_tampered_configuration(self):
        activation.install()
        activation.POOL.write_text('changed')
        with self.assertRaisesRegex(RuntimeError, 'arquivo de site alterado'):
            activation.rollback()
        self.assertEqual(self.current_state, 'active')
        self.assertTrue(activation.NGINX_ENABLED.is_symlink())

    def test_reactivate_after_rollback_reuses_content_and_backup(self):
        activation.install()
        activation.rollback()
        previous = activation.INDEX.read_bytes()
        activation.install(reactivate=True)
        self.assertEqual(self.current_state, 'active')
        self.assertEqual(activation.INDEX.read_bytes(), previous)
        self.assertTrue(activation.NGINX_ENABLED.is_symlink())


if __name__ == '__main__':
    unittest.main()
