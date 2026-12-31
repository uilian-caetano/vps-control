import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_plan import proposal
from site_sftp_external_transaction import material
from site_sftp_external_lease import marker,active_marker

class Marker(unittest.TestCase):
    def setUp(self):
        self.endpoint=proposal(enabled=True,address="192.0.2.10",observed_addresses=["192.0.2.10"],clients=["192.0.2.11"])
        self.pl=material(self.endpoint,"a"*64,generation="b"*64,release="c"*64,protected="d"*64,boot="e"*64,seconds=180)
        self.guard={"table":1,"set":2,"chain":3,"rules":[4,5,6],"approval":self.endpoint["approval"],"timeout":180,"table_name":"vps_control_sftp_guard"}
        self.row=marker(self.pl,self.guard,"1"*32,1_000_000_000)
    def check(self,row=None,**kw):
        opts=dict(plan=self.pl,guard=self.guard,boot=self.pl["boot"],now_ns=2_000_000_000);opts.update(kw)
        return active_marker(self.row if row is None else row,**opts)
    def test_active(self):
        self.assertTrue(self.check())
    def test_expiry_and_boot(self):
        for opts in (dict(now_ns=0),dict(now_ns=self.row["expires_ns"]),dict(boot="f"*64)):
            with self.assertRaises(ValueError):self.check(**opts)
    def test_foreign_state(self):
        for key,value in (("approval","f"*64),("expires_ns",self.row["expires_ns"]+1),("version",True)):
            bad=copy.deepcopy(self.row);bad[key]=value
            with self.assertRaises(ValueError):self.check(bad)
        for patch,key in (({"generation":"f"*64},"plan"),({"table":99},"guard"),({"timeout":181},"guard")):
            with self.assertRaises(ValueError):self.check(**{key:{**getattr(self,"pl" if key=="plan" else "guard"),**patch}})
