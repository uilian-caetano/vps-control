"""Read-only install admission on disposable roots, never live host paths."""
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUARD = ROOT / 'installer/debian/install_state.sh'

class InstallState(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='vps-install-state-')
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def invoke(self, function):
        return subprocess.run(['/bin/sh', '-eu', '-c', '. "$1"; "$3" "$2"',
                               'test', str(GUARD), str(self.root), function],
                              capture_output=True, text=True)

    def state(self):
        p = self.invoke('vps_install_state')
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def create(self, name, *, link=False):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if link:
            p.symlink_to(self.root / 'inexistente')
        else:
            p.write_bytes(b'preserve')
        return p

    def test_clean_and_installer_lock(self):
        self.assertEqual(self.state(), 'clean')
        p = self.create('run/vps-control-install.lock')
        self.assertEqual(self.invoke('vps_require_fresh').returncode, 0)
        self.assertEqual(p.read_bytes(), b'preserve')

    def test_orphans_refused_without_modification(self):
        for name in ('srv/vps-control/sites/alpha/public/file',
                     'var/lib/vps-control-site-backups/opaque',
                     'etc/vps-control-sftp/sshd_config',
                     'var/lib/vps-control-hosting/site-backups/archive',
                     'etc/systemd/system/vps-control-sftp-worker.service',
                     'etc/systemd/system/multi-user.target.wants/vps-control-agent.socket',
                     r'etc/systemd/system/srv-vps\x2dcontrol-sftp-vps\x2dsite\x2dalpha-public.mount',
                     'etc/nginx/sites-enabled/vps-control-public-panel.conf',
                     'etc/letsencrypt/live/vps-control-alpha/fullchain.pem',
                     'etc/php/8.4/fpm/pool.d/vps-site-alpha.conf',
                     'etc/nginx/sites-enabled/vps-site-alpha.conf',
                     'etc/letsencrypt/renewal/vps-control-alpha.conf',
                     'opt/.vps-control-releases/backup/previous.json'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                self.root = pathlib.Path(temp)
                p = self.create(name)
                self.assertEqual(self.state(), 'partial')
                self.assertNotEqual(self.invoke('vps_require_fresh').returncode, 0)
                self.assertEqual(p.read_bytes(), b'preserve')

    def test_dangling_links_are_state(self):
        p = self.create('etc/systemd/system/timers.target.wants/vps-control-sftp-worker.timer', link=True)
        self.assertEqual(self.state(), 'partial')
        self.assertNotEqual(self.invoke('vps_require_fresh').returncode, 0)
        self.assertTrue(p.is_symlink())

    def test_managed_and_legacy(self):
        p = self.create('etc/vps-control-panel/release.json')
        self.assertEqual(self.state(), 'managed')
        self.assertNotEqual(self.invoke('vps_require_fresh').returncode, 0)
        p.unlink()
        self.create('opt/vps-control-lite/file')
        self.assertEqual(self.state(), 'legacy')
        self.assertNotEqual(self.invoke('vps_require_fresh').returncode, 0)

    def test_untrusted_manifest_link_not_managed(self):
        self.create('etc/vps-control-panel/release.json', link=True)
        self.assertEqual(self.state(), 'partial')

    def test_service_identity_only_is_partial(self):
        p = self.create('etc/passwd')
        p.write_text('root:x:0:0:root:/root:/bin/sh\nvps-site-alpha:x:100:100::/nonexistent:/usr/sbin/nologin\n')
        self.assertEqual(self.state(), 'partial')
        self.assertNotEqual(self.invoke('vps_require_fresh').returncode, 0)
        self.assertIn('vps-site-alpha:',p.read_text())

    def test_unrelated_items_not_triggered(self):
        p = self.create('srv/other-project/notes')
        self.create('etc/nginx/sites-available/default')
        self.create('etc/systemd/system/ssh.service')
        self.create('etc/systemd/system/srv-vps-other.mount')
        self.assertEqual(self.state(), 'clean')
        self.assertEqual(p.read_bytes(), b'preserve')

if __name__ == '__main__':
    unittest.main()
