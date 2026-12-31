import unittest,copy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from test_site_sftp_alias_assets import RECS,N,A,B,HASH,P,G
from site_sftp_alias_startup import generation
from site_sftp_alias_assets import assets,read_names
from site_sftp_mixed_inventory import site_for
from site_sftp_external_plan import proposal
from site_sftp_external_projection import projected_config
from site_sftp_external_transaction import material,digest
from site_sftp_external_lease import marker
from site_sftp_external_startup import project

class Startup(unittest.TestCase):
    def setUp(self):
        self.selected=generation(RECS,N)
        self.files,_=assets(RECS,{A.user:HASH},N,P,G,{r["user"] for r in RECS},day=20000)
        self.endpoint=proposal(enabled=True,address="192.0.2.10",observed_addresses=["192.0.2.10"],clients=["192.0.2.11"])
        self.grants={"alpha":["192.0.2.11"]}
        ext=projected_config([(site_for(r),r["method"]) for r in RECS],read_names(N,RECS),self.endpoint,self.grants)
        self.plan=material(self.endpoint,ext["approval"],generation=digest(self.selected),release="a"*64,protected="b"*64,boot="c"*64,seconds=180)
        self.guard={"table":1,"set":2,"chain":3,"rules":[4,5,6],"approval":self.endpoint["approval"],"timeout":180,"table_name":"vps_control_sftp_guard"}
        self.row=marker(self.plan,self.guard,"1"*32,1_000_000_000)
    def call(self,**kw):
        opts=dict(row=self.row,plan=self.plan,guard=self.guard,grants=self.grants,release="a"*64,protected="b"*64,boot="c"*64,now_ns=2_000_000_000,pending=None);opts.update(kw)
        return project(self.files,self.selected,**opts)
    def test_private_projection_only(self):
        before=copy.deepcopy(self.files);out,proof=self.call()
        self.assertEqual(before,self.files)
        self.assertEqual({k:v for k,v in out.items() if k!="sshd_config"},{k:v for k,v in before.items() if k!="sshd_config"})
        self.assertEqual(proof["allow_users"],["alpha@127.0.0.1","beta@127.0.0.1","alpha@192.0.2.11"])
        self.assertNotIn(HASH,str(proof))
    def test_refuse_stale_state_and_scope(self):
        for opts in (dict(pending={}),dict(release="d"*64),dict(protected="d"*64),dict(boot="d"*64),dict(now_ns=self.row["expires_ns"]),dict(grants={"beta":["192.0.2.11"]}),dict(guard={**self.guard,"table":99})):
            with self.subTest(opts=opts),self.assertRaises((RuntimeError,ValueError)):self.call(**opts)
        self.files["sshd_config"]=(b"unsafe",0o600)
        with self.assertRaises(ValueError):self.call()
