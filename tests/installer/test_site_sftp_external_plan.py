import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_plan import proposal

class Endpoint(unittest.TestCase):
    def draft(self, **kw):
        return proposal(**({ "enabled":True,"address":"192.0.2.10","observed_addresses":["192.0.2.10"],"clients":["198.51.100.7"]}|kw))
    def test_default_closed(self):
        v=proposal(enabled=False)
        self.assertEqual(v["listen"],["127.0.0.1:2222"])
        self.assertEqual(v["clients"],[])
    def test_exact_client(self):
        v=self.draft()
        self.assertEqual(v["listen"],["127.0.0.1:2222", "192.0.2.10:2222"])
        self.assertEqual(v["clients"],["198.51.100.7/32"])
        self.assertNotEqual(v["approval"],self.draft(clients=["198.51.100.8"])["approval"])
    def test_canonical(self):
        a=self.draft(clients=["198.51.100.7","198.51.100.8"])
        b=self.draft(clients=["198.51.100.8","198.51.100.7"])
        self.assertEqual(a,b)
    def test_bad_address(self):
        for bad in ["0.0.0.0","::","127.0.0.1","224.1.1.1","169.254.1.2","255.255.255.255","192.0.2.10/24","192.0.2.10; accept","192.0.02.10","192.0.2.10\n"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.draft(address=bad,observed_addresses=[bad])
            with self.subTest(client=bad), self.assertRaises(ValueError):
                self.draft(clients=[bad])
    def test_fail_closed(self):
        for kwargs in [{"observed_addresses":[]},{"clients":[]},{"clients":["192.0.2.10"]},{"clients":["198.51.100.7"]*2},{"observed_addresses":["192.0.2.10"]*2},{"clients":["198.51.100."+str(i) for i in range(17)]},{"enabled":"true"},{"enabled":False}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):self.draft(**kwargs)

class FirewallCandidate(unittest.TestCase):
    def test_only_port_and_sources(self):
        from site_sftp_external_plan import firewall_candidate
        v=proposal(enabled=True,address="192.0.2.10",observed_addresses=["192.0.2.10"],clients=["198.51.100.7"])
        s=firewall_candidate(v)
        self.assertIn('ip daddr 192.0.2.10 ip saddr @clients4 tcp dport 2222 counter return',s)
        self.assertIn('tcp dport 2222 counter drop',s)
        self.assertIn('policy accept',s)
        self.assertNotIn('flush',s)
        self.assertNotIn('dport 22 ',s)
        self.assertNotIn('::',s)
        for x in (proposal(enabled=False),{**v,"clients":["0.0.0.0/0"]},{**v,"approval":"wrong"},{**v,"listen":["127.0.0.1:2222","0.0.0.0:2222"]}):
            with self.assertRaises(ValueError):firewall_candidate(x)

class TimedFixture(unittest.TestCase):
    def test_exclusive_timeout(self):
        from site_sftp_external_plan import timed_fixture_batch
        p=proposal(enabled=True,address="192.0.2.10",observed_addresses=["192.0.2.10"],clients=["198.51.100.7"])
        body=timed_fixture_batch(p,3)
        self.assertTrue(body.startswith("create table inet cdns_sftp_ingress_fixture\n"))
        self.assertIn("flags timeout; timeout 3s;",body)
        self.assertIn("198.51.100.7 timeout 3s",body)
        self.assertIn("tcp dport 2222 counter drop",body)
        for n in (0,1,901,True,"3s"):
            with self.assertRaises(ValueError):timed_fixture_batch(p,n)

if __name__=="__main__":unittest.main()
