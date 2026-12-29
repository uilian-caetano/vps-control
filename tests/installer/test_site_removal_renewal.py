import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_removal_renewal import renewal_matches

class RenewalPolicyTests(unittest.TestCase):
    def setUp(self):
        name="vps-control-alpha";live="/etc/letsencrypt/live/"+name;root="/var/lib/vps-control-acme/challenges/alpha"
        self.c={"slug":"alpha","domains":["alpha.example.net"],"lineage":live,"webroot":root}
        self.config={"version":"4.0","archive_dir":"/etc/letsencrypt/archive/"+name,**{key:live+"/"+key+".pem" for key in ("cert","chain","fullchain","privkey")},"renewalparams":{"authenticator":"webroot","webroot_path":[root],"webroot_map":{"alpha.example.net":root}}}
    def test_exact_managed_lineage(self):
        self.assertTrue(renewal_matches(self.c,self.config))
    def test_refuse_foreign_lineage_and_hooks(self):
        self.config["renewalparams"]["deploy_hook"]="unexpected"
        with self.assertRaises(RuntimeError):renewal_matches(self.c,self.config)
        del self.config["renewalparams"]["deploy_hook"]
        self.config["privkey"]="/etc/letsencrypt/live/other/privkey.pem"
        with self.assertRaises(RuntimeError):renewal_matches(self.c,self.config)
    def test_refuse_additional_names(self):
        self.config["renewalparams"]["webroot_map"]["other.example.net"]=self.c["webroot"]
        with self.assertRaises(RuntimeError):renewal_matches(self.c,self.config)
