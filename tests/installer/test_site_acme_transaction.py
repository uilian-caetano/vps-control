"""Disposable QA transaction tests; no Nginx, Certbot or system services."""

import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
from site_acme_transaction import release, rollback  # noqa: E402
from site_specs import SiteSpec  # noqa: E402


def digest(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(sys.platform.startswith('linux'), 'transação usa flock do Debian')
class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'active.conf'
        self.config.write_bytes(b'previous safe config')
        self.releases = self.root / 'releases'
        self.backups = self.root / 'backups'
        self.locks = self.root / 'locks'
        for path in (self.releases, self.backups, self.locks):
            path.mkdir(mode=0o700)
        self.site = SiteSpec('sample', 'site.example.org')
        self.cert = self.root / 'cert.pem'
        self.chain = self.root / 'chain.pem'
        self.key = self.root / 'key.pem'
        self.trust = self.root / 'trust.pem'
        self.events = []
        self.stage(b'cert-v1')

    def stage(self, cert):
        self.cert.write_bytes(cert)
        self.chain.write_bytes(b'chain')
        self.key.write_bytes(b'key')
        self.key.chmod(0o600)
        self.trust.write_bytes(b'trust')

    def validator(self, domain, cert, chain, key, trust):
        self.events.append('validate')
        if domain != self.site.domain or chain.read_bytes() != b'chain' or key.read_bytes() != b'key':
            raise ValueError('certificado inválido')
        return {'domain': domain, 'certificate_sha256': digest(cert.read_bytes())}

    def preflight(self, site):
        self.assertEqual(site, self.site)
        self.events.append('preflight')

    def nginx_test(self):
        self.events.append('nginx-test')

    def reload(self):
        self.events.append('reload')

    def probe_new(self, domain, fingerprint):
        self.assertEqual(domain, self.site.domain)
        self.assertEqual(fingerprint, digest(self.cert.read_bytes()))
        self.events.append('probe-new')

    def probe_old(self, domain):
        self.assertEqual(domain, self.site.domain)
        self.events.append('probe-old')

    def args(self):
        return dict(cert=self.cert, chain=self.chain, key=self.key, trust=self.trust,
                    config=self.config, releases=self.releases, backups=self.backups,
                    lock=self.locks / 'sample.lock', expected_config_sha256=digest(self.config.read_bytes()),
                    preflight=self.preflight, nginx_test=self.nginx_test, reload=self.reload,
                    probe=self.probe_new, probe_previous=self.probe_old, validator=self.validator)

    def test_install_renew_and_explicit_rollback(self):
        first = release(self.site, **self.args())
        active = self.config.read_bytes()
        self.assertIn(b'listen 443 ssl;', active)
        self.assertTrue((self.backups / first / 'nginx.conf').is_file())
        self.assertLess(self.events.index('validate'), self.events.index('reload'))
        self.stage(b'cert-v2')
        second = release(self.site, **self.args())
        self.assertNotEqual(first, second)
        rollback(self.site, second, config=self.config, backups=self.backups,
                 lock=self.locks / 'sample.lock', expected_active_sha256=digest(self.config.read_bytes()),
                 preflight=self.preflight, nginx_test=self.nginx_test, reload=self.reload,
                 probe=self.probe_old, probe_active=self.probe_old)
        self.assertEqual(self.config.read_bytes(), active)
        self.assertEqual((self.releases / first / 'cert.pem').read_bytes(), b'cert-v1')
        self.assertEqual((self.releases / second / 'cert.pem').read_bytes(), b'cert-v2')

    def test_failure_restores_previous_configuration(self):
        old = self.config.read_bytes()
        def fail():
            self.events.append('nginx-test')
            if self.events.count('nginx-test') == 1:
                raise RuntimeError('sintaxe inválida')
        args = self.args()
        args['nginx_test'] = fail
        with self.assertRaisesRegex(RuntimeError, 'configuração anterior restaurada'):
            release(self.site, **args)
        self.assertEqual(self.config.read_bytes(), old)
        self.assertNotIn('probe-new', self.events)

    def test_failed_https_probe_restores_previous_configuration(self):
        old = self.config.read_bytes()
        args = self.args()
        args['probe'] = lambda domain, fingerprint: (_ for _ in ()).throw(RuntimeError('HTTPS falhou'))
        with self.assertRaisesRegex(RuntimeError, 'configuração anterior restaurada'):
            release(self.site, **args)
        self.assertEqual(self.config.read_bytes(), old)
        self.assertEqual(self.events.count('reload'), 2)

    def test_corrupt_backup_refuses_explicit_rollback(self):
        generation = release(self.site, **self.args())
        active = self.config.read_bytes()
        (self.backups / generation / 'nginx.conf').write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'backup divergente'):
            rollback(self.site, generation, config=self.config, backups=self.backups,
                     lock=self.locks / 'sample.lock', expected_active_sha256=digest(active),
                     preflight=self.preflight, nginx_test=self.nginx_test, reload=self.reload,
                     probe=self.probe_old, probe_active=self.probe_old)
        self.assertEqual(self.config.read_bytes(), active)

    def test_tamper_and_local_site_are_rejected_before_change(self):
        old = self.config.read_bytes()
        args = self.args()
        args['expected_config_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'configuração ativa alterada'):
            release(self.site, **args)
        with self.assertRaises(ValueError):
            release(SiteSpec('sample', 'sample.test', local=True), **self.args())
        self.assertEqual(self.config.read_bytes(), old)


if __name__ == '__main__':
    unittest.main()
