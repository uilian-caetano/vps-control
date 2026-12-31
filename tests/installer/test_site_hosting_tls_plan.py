from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_hosting_tls_plan import plan
from site_specs import SiteSpec


class HostingTlsTests(unittest.TestCase):
    def setUp(self):
        self.site=SiteSpec("test-site","qa.example.net")
        self.names=[self.site.domain,"www.qa.example.net"]
        self.ips={"8.8.8.8","2001:4860:4860::8888"}
        self.dns={name:{"domain":name,"A":{"status":"resolvido","addresses":["8.8.8.8"]},
                        "AAAA":{"status":"resolvido","addresses":["2001:4860:4860::8888"]}}
                  for name in self.names}

    def test_preserves_aliases_and_protections(self):
        result=plan(self.site,self.names,self.ips,self.dns,set())
        self.assertEqual(result["domains"],self.names)
        value=result["https"]
        self.assertEqual(value.count("listen 443 ssl;"),2)
        self.assertEqual(value.count("listen [::]:443 ssl;"),2)
        self.assertEqual(value.count("fullchain.pem;"),2)
        self.assertEqual(value.count("location ^~ /.well-known/acme-challenge/"),2)
        self.assertEqual(value.count("location ~ /\\. { deny all; }"),4)
        for segment in value.split("server {")[1:]:
            self.assertLess(segment.index("location ~ /\\."),segment.index("location ~ \\.php"))
        self.assertIn("root /var/lib/vps-control-acme/challenges/test-site;",value)
        self.assertEqual(result["command"].count("--domain"),2)
        self.assertIn("www.qa.example.net",result["command"])

    def test_dns_conflict_and_bad_email_rejected(self):
        with self.assertRaises(ValueError):
            plan(self.site,self.names,self.ips,self.dns,{self.names[1]})
        with self.assertRaises(ValueError):
            plan(self.site,self.names,self.ips,self.dns,set(),contact="bad; contact")
        with self.assertRaises(ValueError):
            plan(self.site,self.names,{"8.8.8.8"},self.dns,set())

    def test_v4_only_matches_live_qa_model(self):
        import hashlib
        site=SiteSpec("teste-cdns-dev-br","teste.cdns.dev.br")
        dns={site.domain:{"domain":site.domain,"A":{"status":"resolvido","addresses":["191.252.241.116"]},
                          "AAAA":{"status":"sem_registro","addresses":[]}}}
        result=plan(site,[site.domain],{"191.252.241.116"},dns,set())
        # Use only the intended IPv4 listener and certificate chain.
        self.assertNotIn("listen [::]",result["https"])
        self.assertNotIn("ssl_certificate /etc/letsencrypt/live/vps-control-teste-cdns-dev-br/cert.pem",result["https"])
        self.assertEqual(hashlib.sha256(result["https"].encode()).hexdigest(),
                         "8220507de23f2084baa4db1711f9c1131fd6d228ac6f1553d940b2c626bcf678")


if __name__=="__main__":
    unittest.main()
