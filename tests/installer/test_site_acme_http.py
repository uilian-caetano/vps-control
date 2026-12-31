"""Check that QA challenge backup cannot redirect a restored default site."""

from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
from qa_acme_http import validate_manifest  # noqa: E402


class QaChallengeManifestTests(unittest.TestCase):
    def test_cli_loads_in_isolated_python(self):
        script = Path(__file__).resolve().parents[2] / 'installer/debian/qa_acme_http.py'
        result = subprocess.run([sys.executable, '-I', '-B', str(script), '--help'],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_default_is_exact_or_absent(self):
        base = {'slug': 'qa-site', 'domain': 'qa.cdns.dev.br', 'expected_ip': '191.252.241.116',
                'config_sha256': 'a' * 64, 'default': 'absent'}
        validate_manifest(base)
        validate_manifest(dict(base, default='symlink', target='/etc/nginx/sites-available/default'))
        validate_manifest(dict(base, default='symlink', target='../sites-available/default'))
        for bad in (dict(base, target='/tmp/evil'),
                    dict(base, default='symlink', target='/tmp/evil'),
                    dict(base, config_sha256='short')):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                validate_manifest(bad)


if __name__ == '__main__':
    unittest.main()
