"""Reject local, ambiguous, or mismatched DNS before public issuance."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
from site_public_policy import eligible  # noqa: E402
from site_specs import SiteSpec  # noqa: E402


def answer(domain='example.org', a=None, aaaa=None):
    a = ['8.8.8.8'] if a is None else a
    aaaa = [] if aaaa is None else aaaa
    return {'domain': domain,
            'A': {'status': 'resolvido' if a else 'sem_registro', 'addresses': a},
            'AAAA': {'status': 'resolvido' if aaaa else 'sem_registro', 'addresses': aaaa}}


class PublicPolicyTests(unittest.TestCase):
    def test_matching_public_dns_is_eligible_for_preflight_only(self):
        site = SiteSpec('sample', 'example.org')
        self.assertEqual(eligible(site, {'8.8.8.8'}, answer()),
                         {'domain': 'example.org', 'addresses': ['8.8.8.8'],
                          'challenge': 'http-01', 'port': 80})

    def test_local_and_private_addresses_rejected(self):
        with self.assertRaises(ValueError):
            eligible(SiteSpec('sample', 'sample.test', local=True), {'8.8.8.8'}, answer('sample.test'))
        with self.assertRaises(ValueError):
            eligible(SiteSpec('sample', 'example.org'), {'127.0.0.1'}, answer(a=['127.0.0.1']))
        with self.assertRaises(ValueError):
            eligible(SiteSpec('sample', 'sample.internal'), {'8.8.8.8'}, answer('sample.internal'))

    def test_mismatch_and_unavailable_dns_rejected(self):
        site = SiteSpec('sample', 'example.org')
        with self.assertRaises(ValueError):
            eligible(site, {'1.1.1.1'}, answer())
        with self.assertRaises(ValueError):
            eligible(site, {'8.8.8.8'}, answer(domain='other.org'))
        unavailable = answer()
        unavailable['AAAA']['status'] = 'indisponivel'
        with self.assertRaises(ValueError):
            eligible(site, {'8.8.8.8'}, unavailable)

    def test_mixed_or_duplicate_addresses_rejected(self):
        site = SiteSpec('sample', 'example.org')
        with self.assertRaises(ValueError):
            eligible(site, {'8.8.8.8'}, answer(a=['8.8.8.8', '10.0.0.1']))
        with self.assertRaises(ValueError):
            eligible(site, {'8.8.8.8'}, answer(aaaa=['8.8.8.8']))


if __name__ == '__main__':
    unittest.main()
