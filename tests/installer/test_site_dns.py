"""DNS output cannot turn into a request destination."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_dns import lookup  # noqa: E402
from site_specs import SiteSpec  # noqa: E402


class DnsTests(unittest.TestCase):
    def test_ipv4_mapped_ahostsv6_is_not_aaaa(self):
        site = SiteSpec('qa-site', 'qa.cdns.dev.br')

        def fake_run(command, **_kwargs):
            answer = ('191.252.241.116 STREAM qa.cdns.dev.br\n' if command[1] == 'ahostsv4'
                      else '::ffff:191.252.241.116 STREAM qa.cdns.dev.br\n')
            return SimpleNamespace(returncode=0, stdout=answer)

        with patch('site_dns.subprocess.run', side_effect=fake_run):
            data = lookup(site)
        self.assertEqual(data['A'], {'status': 'resolvido', 'addresses': ['191.252.241.116']})
        self.assertEqual(data['AAAA'], {'status': 'sem_registro', 'addresses': []})

    def test_only_validated_domain_is_queried(self):
        site = SiteSpec("demo", "demo.test", local=True)
        calls = []

        def fake_run(command, **_kwargs):
            calls.append(command)
            return SimpleNamespace(returncode=0, stdout="127.0.0.1 STREAM demo.test\n")

        with patch("site_dns.subprocess.run", side_effect=fake_run):
            data = lookup(site)
        self.assertEqual(calls, [
            ["/usr/bin/getent", "ahostsv4", "demo.test"],
            ["/usr/bin/getent", "ahostsv6", "demo.test"],
        ])
        self.assertEqual(data["A"]["addresses"], ["127.0.0.1"])
        self.assertEqual(data["AAAA"]["addresses"], [])

    def test_invalid_site_and_timeout_are_rejected(self):
        with self.assertRaises(ValueError):
            lookup("localhost")
        with self.assertRaises(ValueError):
            lookup(SiteSpec("demo", "demo.test", local=True), timeout=10)


if __name__ == "__main__":
    unittest.main()
