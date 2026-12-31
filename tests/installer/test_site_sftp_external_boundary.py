import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_boundary import network,admin_listener
from site_sftp_external_plan import proposal
class Boundary(unittest.TestCase):
    def setUp(self):
        self.plan=proposal(enabled=True,address="192.0.2.10",observed_addresses=["192.0.2.10"],clients=["192.0.2.11"])
        self.addrs=[{"ifname":"eth0","ifindex":2,"flags":["UP"],"addr_info":[{"local":"192.0.2.10","scope":"global","family":"inet","prefixlen":24}]}]
        self.routes={"192.0.2.11":[{"dst":"192.0.2.11","from":"192.0.2.10","dev":"eth0"}]}
    def test_exact(self):
        self.assertEqual(network(self.plan,self.addrs,self.routes)["interface"]["dev"],"eth0")
        self.assertEqual(admin_listener('LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=99,fd=4))',99),["0.0.0.0:22"])
    def test_wrong_route(self):
        for k,v in (("dev","lo"),("from","192.0.2.99"),("dst","192.0.2.99"),("type","blackhole")):
            bad=copy.deepcopy(self.routes);bad["192.0.2.11"][0][k]=v
            with self.assertRaises(ValueError):network(self.plan,self.addrs,bad)
        with self.assertRaises(ValueError):network(self.plan,self.addrs*2,self.routes)
        with self.assertRaises(ValueError):admin_listener('LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=99,fd=4),("other",pid=100,fd=3))',99)
