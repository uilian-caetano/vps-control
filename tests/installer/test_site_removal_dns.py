import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_plan import PublicationTarget,SiteSpec
from site_cloudflare_zone_policy import ZonePolicy
from site_removal_dns import preflight,apply

class Client:
    def __init__(self,records):self.items=records;self.calls=[]
    def verify_zone(self):pass
    def records(self,name):return self.items
    def delete_owned(self,site,ips,record,confirm=False):
        assert confirm;self.calls.append(record["id"]);return "deleted"

class RemovalDnsTests(unittest.TestCase):
    def setUp(self):
        site=SiteSpec("alpha","alpha.example.net");self.target=PublicationTarget(1,10,site,(site.domain,))
        self.policy=ZonePolicy.parse({"zone_name":"example.net","zone_id":"a"*32,"allowed_domains":[site.domain]})
        self.ips={"8.8.8.8"};self.owned={"id":"b"*32,"zone_id":"a"*32,"type":"A","name":site.domain,"content":"8.8.8.8","ttl":300,"proxied":False}
        self.value={"fingerprint":self.target.fingerprint,"records":[self.owned]}
    def test_preserve_unowned_and_remove_only_owned(self):
        client=Client([dict(self.owned),dict(self.owned,id="c"*32)])
        plan=preflight(self.target,self.policy,self.ips,self.value,client)
        self.assertEqual(plan["preserved"],1);self.assertEqual(client.calls,[])
        with self.assertRaises(RuntimeError):apply(self.target,self.ips,client,plan)
        self.assertEqual(apply(self.target,self.ips,client,plan,confirm=True),{"deleted":1,"already_absent":0,"preserved":1})
        self.assertEqual(client.calls,["b"*32])
    def test_modified_refuses_all_mutation(self):
        client=Client([dict(self.owned,ttl=60)])
        with self.assertRaises(RuntimeError):preflight(self.target,self.policy,self.ips,self.value,client)
        self.assertEqual(client.calls,[])
    def test_missing_never_adopts_matching_value(self):
        client=Client([dict(self.owned,id="c"*32)])
        plan=preflight(self.target,self.policy,self.ips,self.value,client)
        self.assertEqual(plan["absent"],1);self.assertEqual(plan["eligible"],[])
        self.assertEqual(apply(self.target,self.ips,client,plan,confirm=True)["deleted"],0)
