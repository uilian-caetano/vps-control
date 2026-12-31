import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_login_names import candidate_config
from site_sftp_external_plan import proposal
from site_sftp_external_projection import projected_config,scoped_users

class AliasProjection(unittest.TestCase):
    def setUp(self):
        self.a=SiteSpec("alpha","alpha.test",local=True)
        self.b=SiteSpec("beta","beta.test",local=True)
        self.entries=[(self.a,"key"),(self.b,"password")]
        self.names={"alpha":("alpha.test",1001,1001,"alpha"),"beta":("beta.test",1002,1002,"beta")}
        self.endpoint=proposal(enabled=True,address="192.0.2.10",observed_addresses=["192.0.2.10"],clients=["198.51.100.7"])
    def test_exact_source_per_login(self):
        out=projected_config(self.entries,self.names,self.endpoint,{"alpha":["198.51.100.7"]})
        self.assertEqual(out["allow_users"],["alpha@127.0.0.1","beta@127.0.0.1","alpha@198.51.100.7"])
        self.assertIn("ListenAddress 192.0.2.10",out["config"])
        self.assertNotIn("beta@198.51.100.7",out["config"])
        base=candidate_config(self.entries,self.names)
        self.assertEqual(out["config"].replace("ListenAddress 192.0.2.10\n","").replace("AllowUsers "+" ".join(out["allow_users"]),"AllowUsers alpha beta"),base)
        self.assertNotEqual(out["approval"],projected_config(self.entries,self.names,self.endpoint,{"beta":["198.51.100.7"]})["approval"])
    def test_wrong_grants(self):
        for g in ({},{"missing":["198.51.100.7"]},{"alpha":[]},{"alpha":["198.51.100.8"]},{"alpha":["198.51.100.7","198.51.100.7"]}):
            with self.subTest(grants=g),self.assertRaises(ValueError):projected_config(self.entries,self.names,self.endpoint,g)
    def test_generation_bound(self):
        new=dict(self.names);new["alpha"]=("alpha.test",1003,1003,"alpha")
        a=projected_config(self.entries,self.names,self.endpoint,{"alpha":["198.51.100.7"]})
        b=projected_config(self.entries,new,self.endpoint,{"alpha":["198.51.100.7"]})
        self.assertNotEqual(a["approval"],b["approval"])
