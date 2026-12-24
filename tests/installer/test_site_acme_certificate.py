"""Exercise public certificate rejection before deployment in disposable files."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
from site_acme_certificate import validate  # noqa: E402


@unittest.skipUnless(Path('/usr/bin/openssl').is_file(), 'OpenSSL disponível no Debian')
class CertificateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ca = self.root / 'ca.crt'
        self.ca_key = self.root / 'ca.key'
        self.key = self.root / 'site.key'
        self.cert = self.root / 'site.crt'
        self.chain = self.root / 'chain.crt'
        self.csr = self.root / 'site.csr'
        self.ext = self.root / 'extension.cnf'
        self.ext.write_text('subjectAltName=DNS:site.example.org\nextendedKeyUsage=serverAuth\n')
        self.openssl('req', '-x509', '-newkey', 'rsa:2048', '-sha256', '-nodes', '-days', '365',
                 '-subj', '/CN=Disposable Test CA', '-addext', 'basicConstraints=critical,CA:TRUE',
                 '-keyout', str(self.ca_key), '-out', str(self.ca))
        self.openssl('req', '-newkey', 'rsa:2048', '-sha256', '-nodes', '-subj', '/CN=site.example.org',
                 '-keyout', str(self.key), '-out', str(self.csr))
        self.key.chmod(0o600)

    def openssl(self, *args):
        subprocess.run(['/usr/bin/openssl', *args], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=15)

    def sign(self, days=60):
        self.openssl('x509', '-req', '-sha256', '-days', str(days), '-in', str(self.csr),
                 '-CA', str(self.ca), '-CAkey', str(self.ca_key), '-CAcreateserial',
                 '-extfile', str(self.ext), '-out', str(self.cert))
        shutil.copyfile(self.ca, self.chain)

    def test_valid_certificate_and_key(self):
        self.sign()
        result = validate('site.example.org', self.cert, self.chain, self.key, self.ca)
        self.assertEqual(result['domain'], 'site.example.org')
        self.assertEqual(len(result['certificate_sha256']), 64)

    def test_wrong_name_and_expiry_rejected(self):
        self.sign(days=1)
        with self.assertRaises(ValueError):
            validate('other.example.org', self.cert, self.chain, self.key, self.ca)
        with self.assertRaises(ValueError):
            validate('site.example.org', self.cert, self.chain, self.key, self.ca)

    def test_wrong_key_and_symlink_rejected(self):
        self.sign()
        other = self.root / 'other.key'
        self.openssl('genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', str(other))
        other.chmod(0o600)
        with self.assertRaises(ValueError):
            validate('site.example.org', self.cert, self.chain, other, self.ca)
        link = self.root / 'link.key'
        link.symlink_to(self.key)
        with self.assertRaises(ValueError):
            validate('site.example.org', self.cert, self.chain, link, self.ca)


if __name__ == '__main__':
    unittest.main()
