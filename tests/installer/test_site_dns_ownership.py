from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_dns_ownership import append_record,removal_match
from site_cloudflare_zone_policy import ZonePolicy
from site_publication_plan import PublicationTarget
from site_specs import SiteSpec

class OwnershipTests(unittest.TestCase):
    def setUp(self):
        site=SiteSpec("sample","sample.example.net")
        self.target=PublicationTarget(1,100,site,(site.domain,))
        self.policy=ZonePolicy.parse({"zone_id":"a"*32,"zone_name":"example.net","mode":"zone","allowed_domains":[]})
        self.ips={"8.8.8.8"}
        self.record={"id":"b"*32,"zone_id":"a"*32,"type":"A","name":site.domain,"content":"8.8.8.8","ttl":300,"proxied":False}

    def test_exact_id_and_value_required(self):
        evidence=append_record(self.target,self.policy,self.ips,None,self.record)
        self.assertEqual(evidence["records"],[self.record])
        self.assertTrue(removal_match(self.record,self.record))
        for value in ({**self.record,"id":"c"*32},{**self.record,"content":"1.1.1.1"},{**self.record,"ttl":120},{**self.record,"proxied":True}):
            self.assertFalse(removal_match(self.record,value))
        with self.assertRaises(RuntimeError):append_record(self.target,self.policy,self.ips,evidence,self.record)

    def test_wrong_site_zone_ip_rejected(self):
        for value in ({**self.record,"name":"other.example.net"},{**self.record,"zone_id":"c"*32},{**self.record,"content":"127.0.0.1"}):
            with self.assertRaises(RuntimeError):append_record(self.target,self.policy,self.ips,None,value)
