import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_transaction import material,digest,enable,revoke
M=material({"enabled":True,"approval":"a"*64},"b"*64,generation="c"*64,release="d"*64,protected="e"*64,boot="f"*64,seconds=180)
class Fake:
    def __init__(self,fail=None,unknown=False):
        self.events=[];self.g=None;self.marker=False;self.external=False;self.allowed=False;self.fail=fail;self.unknown=unknown;self.rows=[]
    def preflight(self):return M
    def local_clear(self,m):return not self.external
    def lease_absent(self,m):return not self.marker
    def guard_absent(self,m):return self.g is None and not self.unknown
    def record(self,row,initial):self.rows.append(row)
    def install_guard(self,m):self.events.append("install");self.g={"table":5};self.allowed=True;return self.g
    def prove_guard(self,m,g,active):return self.g==g and self.allowed==active
    def write_lease(self,m,g):
        self.events.append("marker");self.marker=True;return self.fail!="marker"
    def start_external(self,m,g):
        assert self.g and self.allowed and self.marker
        self.events.append("start");self.external=True;return self.fail!="start"
    def prove_external(self,m,g):return self.external and self.fail!="verify"
    def protected(self,m):return True
    def exact_owned_guard(self,m):return None if self.unknown else self.g
    def fence(self,m,g):self.events.append("fence");self.allowed=False;return True
    def clear_lease(self,m,g):self.events.append("clear");self.marker=False;return True
    def recover_local(self,m,g):
        self.events.append("local")
        if self.fail=="local":return False
        self.external=False;return True
    def remove_guard(self,m,g):
        assert not self.external and not self.allowed and not self.marker
        self.events.append("remove");self.g=None;return True
class Lease(unittest.TestCase):
    def run_enable(self,r):return enable(r,"1"*32,digest(M),confirmed=True,snapshot=True,console=True)
    def test_approved_order(self):
        r=Fake();self.assertEqual(self.run_enable(r)["status"],"done");self.assertEqual(r.events,["install","marker","start"])
        self.assertEqual(revoke(r,r.rows[-1])["status"],"closed")
        self.assertEqual(r.events[-4:],["fence","clear","local","remove"])
    def test_failures(self):
        for stage in ("marker","start","verify"):
            r=Fake(stage)
            with self.assertRaises(RuntimeError):self.run_enable(r)
            self.assertEqual(r.events[-4:],["fence","clear","local","remove"])
            self.assertEqual(r.rows[-1]["phase"],"rolled_back");self.assertFalse(r.external)
    def test_no_removal_if_local_unproved(self):
        r=Fake();self.run_enable(r);r.fail="local"
        with self.assertRaises(ValueError):revoke(r,r.rows[-1])
        self.assertFalse(r.allowed);self.assertTrue(r.g);self.assertNotIn("remove",r.events)
    def test_wrong_confirmation(self):
        r=Fake()
        with self.assertRaises(ValueError):enable(r,"1"*32,digest(M),confirmed=True,snapshot=False,console=True)
        self.assertEqual(r.events,[])
