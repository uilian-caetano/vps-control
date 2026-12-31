"""The future public challenge plan stays scoped and inert."""

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
from site_acme_plan import plan  # noqa: E402
from site_specs import SiteSpec  # noqa: E402


SITE = SiteSpec('sample', 'site.example.org')
DNS = {'domain': SITE.domain,
       'A': {'status': 'resolvido', 'addresses': ['8.8.8.8']},
       'AAAA': {'status': 'sem_registro', 'addresses': []}}


class AcmePlanTests(unittest.TestCase):
    def test_scoped_challenge_and_argv(self):
        result = plan(SITE, {'8.8.8.8'}, DNS, 'ops@example.org')
        self.assertIn('listen 80;', result.server)
        self.assertIn('listen [::]:80;', result.server)
        self.assertIn('location ^~ /.well-known/acme-challenge/', result.server)
        self.assertIn('location / { return 404; }', result.server)
        self.assertNotIn('ssl_certificate', result.server)
        self.assertEqual(result.command[0:3], ('/usr/bin/certbot', 'certonly', '--webroot'))
        self.assertEqual(result.command[result.command.index('--domain') + 1], SITE.domain)
        self.assertEqual(result.webroot, '/var/lib/vps-control-acme/challenges/sample')

    def test_local_or_mismatched_site_is_rejected(self):
        with self.assertRaises(ValueError):
            plan(SiteSpec('sample', 'sample.test', local=True), {'8.8.8.8'}, DNS, 'ops@example.org')
        with self.assertRaises(ValueError):
            plan(SITE, {'8.8.8.8'}, {**DNS, 'domain': 'other.org'}, 'ops@example.org')
        with self.assertRaises(ValueError):
            plan(SITE, {'1.1.1.1'}, DNS, 'ops@example.org')

    def test_email_cannot_become_an_option(self):
        with self.assertRaises(ValueError):
            plan(SITE, {'8.8.8.8'}, DNS, '--config-dir=/tmp/x')
        with self.assertRaises(ValueError):
            plan(SITE, {'8.8.8.8'}, DNS, 'a@example.org\n--test')

    @unittest.skipUnless(shutil.which('nginx'), 'Nginx disponível no CI Debian')
    def test_generated_server_has_valid_nginx_syntax(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'nginx.conf'
            prefix = f'pid {temporary}/nginx.pid;\nerror_log stderr;\nevents {{}}\nhttp {{\naccess_log off;\n'
            for module in ('client_body', 'proxy', 'fastcgi', 'uwsgi', 'scgi'):
                prefix += f'{module}_temp_path {temporary}/{module};\n'
            server = plan(SITE, {'8.8.8.8'}, DNS, 'ops@example.org').server
            if os.geteuid() != 0:
                server = server.replace('listen 80;', 'listen 127.0.0.1:18080;')
                server = server.replace('listen [::]:80;', 'listen [::1]:18080;')
            path.write_text(prefix + server + '}\n')
            result = subprocess.run(['nginx', '-e', 'stderr', '-t', '-c', str(path)], capture_output=True, text=True, timeout=8)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
