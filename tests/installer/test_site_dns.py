"""DNS output cannot turn into a request destination."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_dns import lookup,lookup_public,public_answer  # noqa: E402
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

    def test_public_answer_exact_name_and_type(self):
        name="uilian.cdns.dev.br";data={"Status":0,"TC":False,"Question":[{"name":name+".","type":1}],"Answer":[{"name":name,"type":1,"data":"8.8.8.8"}]}
        self.assertEqual(public_answer(data,name,4)["addresses"],["8.8.8.8"])
        with self.assertRaises(ValueError):public_answer(data|{"Answer":[{"name":"other.net","type":1,"data":"8.8.8.8"}]},name,4)
        with self.assertRaises(ValueError):public_answer(data|{"Answer":[{"name":name,"type":5,"data":"other.net"}]},name,4)

    def test_two_public_resolvers_must_agree(self):
        site=SiteSpec("demo","site.example.net")
        yes={"status":"resolvido","addresses":["8.8.8.8"]};no={"status":"sem_registro","addresses":[]}
        with patch("site_dns._public_query",side_effect=[yes,yes,no,no]) as query:
            self.assertEqual(lookup_public(site),{"domain":site.domain,"A":yes,"AAAA":no})
            self.assertEqual({c.args[0] for c in query.call_args_list},{"cloudflare-dns.com","dns.google"})
        with patch("site_dns._public_query",side_effect=[yes,no,no,no]):
            self.assertEqual(lookup_public(site)["A"]["status"],"indisponivel")
        with self.assertRaises(ValueError):lookup_public(SiteSpec("demo","demo.test",local=True))

    def test_invalid_site_and_timeout_are_rejected(self):
        with self.assertRaises(ValueError):
            lookup("localhost")
        with self.assertRaises(ValueError):
            lookup(SiteSpec("demo", "demo.test", local=True), timeout=10)


if __name__ == "__main__":
    unittest.main()
