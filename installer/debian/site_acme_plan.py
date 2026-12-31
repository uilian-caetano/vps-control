"""Inert HTTP-01 challenge and Certbot plan for a validated public site.

No command is executed and no configuration is installed by this module.
"""

from dataclasses import dataclass
import re

from site_public_policy import eligible
from site_specs import SiteSpec


_EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\Z")


@dataclass(frozen=True)
class AcmePlan:
    site: SiteSpec
    webroot: str
    server: str
    command: tuple[str, ...]


def plan(site: SiteSpec, expected_ips: set[str], dns: dict, contact_email: str) -> AcmePlan:
    """Create inert QA artifacts after independent eligibility validation."""
    eligible(site, expected_ips, dns)
    if (not isinstance(contact_email, str) or len(contact_email) > 254 or
            not _EMAIL.fullmatch(contact_email) or '..' in contact_email):
        raise ValueError('contato ACME inválido')
    root = f'/var/lib/vps-control-acme/challenges/{site.slug}'
    server = (f'server {{\n    listen 80;\n    listen [::]:80;\n'
              f'    server_name {site.domain};\n'
              f'    if ($host != {site.domain}) {{ return 444; }}\n'
              '    server_tokens off;\n'
              '    location ^~ /.well-known/acme-challenge/ {\n'
              f'        root {root};\n'
              '        default_type text/plain;\n'
              '        try_files $uri =404;\n'
              '    }\n'
              '    location / { return 404; }\n'
              '}\n')
    command = ('/usr/bin/certbot', 'certonly', '--webroot', '--webroot-path', root,
               '--cert-name', f'vps-control-{site.slug}', '--domain', site.domain,
               '--email', contact_email, '--agree-tos', '--non-interactive')
    return AcmePlan(site, root, server, command)
