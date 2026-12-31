from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from panel_public_plan import plan


class PlanTests(unittest.TestCase):
    def dns(self,v4=(),v6=()):
        return {"domain":"panel.example.net","A":{"status":"resolvido" if v4 else "sem_registro","addresses":list(v4)},
                "AAAA":{"status":"resolvido" if v6 else "sem_registro","addresses":list(v6)}}

    def test_exact_v4_plan(self):
        value=plan("panel.example.net",8443,{"8.8.8.8"},self.dns(["8.8.8.8"]),set(),{80,443},allow_public=True)
        self.assertEqual(value["families"],[4])
        self.assertIn("listen 8443 ssl;",value["config"])
        self.assertNotIn("[::]",value["config"])
        self.assertNotIn("proxy_pass",value["challenge"])
        self.assertTrue(value["requires_confirmation"])

    def test_dual_stack(self):
        value=plan("panel.example.net",8443,{"8.8.8.8","2001:4860:4860::8888"},
                   self.dns(["8.8.8.8"],["2001:4860:4860::8888"]),set(),set(),allow_ips=["192.0.2.1"])
        self.assertIn("listen [::]:80;",value["config"])
        self.assertIn("listen [::]:8443 ssl default_server;",value["config"])
        self.assertIn("listen [::]:443 ssl;",value["config"])
        self.assertIn("deny all;",value["config"])

    def test_refuse_collisions_or_dns_mismatch(self):
        for names,ports,dns in [({"PANEL.EXAMPLE.NET"},set(),self.dns(["8.8.8.8"])),
                               (set(),{8443},self.dns(["8.8.8.8"])),
                               (set(),set(),self.dns(["1.1.1.1"])),
                               (set(),set(),self.dns(["127.0.0.1"]))]:
            with self.assertRaises(ValueError):
                plan("panel.example.net",8443,{"8.8.8.8"},dns,names,ports,allow_public=True)

    def test_access_requires_explicit_policy(self):
        with self.assertRaises(ValueError):
            plan("panel.example.net",8443,{"8.8.8.8"},self.dns(["8.8.8.8"]),set(),set())


if __name__=="__main__":
    unittest.main()
