import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_firewall_plan import *

class FirewallPlanTests(unittest.TestCase):
    protected=['8.8.8.8']
    def test_fixed_web_scope(self):
        p=plan([], 'block', '1.1.1.1', self.protected)
        self.assertEqual(p['ports'],[80,443]);self.assertIn('policy accept',p['candidate']);self.assertIn('1.1.1.1',p['candidate'])
        for bad in ('flush ruleset','dport 22','8443','policy drop'):
            self.assertNotIn(bad,p['candidate'])
        q=plan(p['after'],'unblock','1.1.1.1',self.protected)
        self.assertEqual(q['after'],[]);self.assertNotEqual(q['approval'],p['approval'])
    def test_ipv6_and_protected_refused(self):
        p=plan([],'block','2606:4700:4700::1111',self.protected)
        self.assertIn('ip6 saddr @blocked6',p['candidate'])
        for address in ('8.8.8.8','127.0.0.1','10.0.0.1','1.1.1.0/24','1.1.1.1; drop','::ffff:1.1.1.1','ff02::1'):
            with self.assertRaises(ValueError):plan([],'block',address,self.protected)
        with self.assertRaises(ValueError):plan([],'block','1.1.1.1',[])
    def test_refuse_arbitrary_action_and_duplicates(self):
        with self.assertRaises(ValueError):plan([],'flush','1.1.1.1',self.protected)
        with self.assertRaises(ValueError):plan(['1.1.1.1'],'block','1.1.1.1',self.protected)
if __name__=='__main__':unittest.main()
