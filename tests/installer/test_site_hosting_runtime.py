import json
import pathlib
import os
import tempfile
from unittest.mock import patch, Mock
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/"installer/debian"))
import hosting_runtime as runtime


class RuntimePolicyTests(unittest.TestCase):
    def test_capacity(self):
        runtime.capacity(691*1024,2)
        with self.assertRaises(RuntimeError):
            runtime.capacity(500*1024,2)
        with self.assertRaises(RuntimeError):
            runtime.capacity(-1,1)

    def test_light_admission_keeps_reserve_and_existing_worker_budget(self):
        self.assertEqual(runtime.admission_profile(704*1024,4),2)
        self.assertEqual(runtime.admission_profile(653*1024,4),1)
        self.assertEqual(runtime.admission_profile(900*1024,4,prefer_light=True),1)
        with self.assertRaises(runtime.CapacityError):runtime.admission_profile(639*1024,4)
        with self.assertRaises(RuntimeError):runtime.admission_profile(900*1024,True)
        with self.assertRaises(RuntimeError):runtime.worker_capacity(-1,1)

    def test_public_ip(self):
        self.assertEqual(json.loads(runtime.approved_config(["1.1.1.1"]))["approved_ips"],["1.1.1.1"])
        for bad in ([],["127.0.0.1"],["192.168.0.1"],["1.1.1.1","1.1.1.1"]):
            with self.assertRaises((ValueError,RuntimeError)):
                runtime.approved_config(bad)

    def test_idle_not_shared(self):
        self.assertIn(b"listen.owner = root",runtime.IDLE)
        self.assertIn(b"listen.mode = 0600",runtime.IDLE)
        self.assertIn(b"pm = ondemand",runtime.IDLE)


@unittest.skipUnless(getattr(os,"geteuid",lambda:1)()==0,"root fixture in disposable Debian")
class RuntimeTransactionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=pathlib.Path(temp.name)
        self.pools=root/"pools"; self.pools.mkdir()
        self.state=root/"state"
        self.public=root/"public.json"
        self.mask=root/"php-fpm.service"; self.mask.symlink_to("/dev/null")
        self.stock=self.pools/"www.conf"; self.stock.write_bytes(b"[www]\n")
        self.active=False
        self.failure=False
        patcher=patch.multiple(runtime,POOLS=self.pools,STATE=self.state,PUBLIC=self.public,MASK=self.mask,
                              stock_pool=lambda p:p.read_bytes(),available_memory=lambda:700*1024,
                              health=lambda:None,run=lambda *a,**kw:Mock(stdout=""),ctl=self.ctl)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ctl(self,*args,**kwargs):
        action=args[0]
        if action=="is-active":
            return Mock(stdout="active\n" if self.active else "inactive\n")
        if action=="unmask":
            self.mask.unlink()
        elif action=="enable":
            self.active=True
            if self.failure:
                self.failure=False
                raise RuntimeError("simulated start failure")
        elif action=="disable":
            self.active=False
        elif action=="mask":
            self.mask.symlink_to("/dev/null")
        return Mock(stdout="")

    def test_prepare_restore(self):
        runtime.prepare(["1.1.1.1"])
        self.assertTrue(self.active)
        self.assertFalse(self.stock.exists())
        self.assertEqual((self.pools/runtime.IDLE_NAME).read_bytes(),runtime.IDLE)
        self.assertTrue(self.public.is_file())
        runtime.restore()
        self.assertFalse(self.active)
        self.assertTrue(self.mask.is_symlink())
        self.assertEqual(self.stock.read_bytes(),b"[www]\n")
        self.assertFalse(self.public.exists())
        self.assertEqual(json.loads((self.state/"runtime.json").read_text())["status"],"rolled_back")

    def test_failed_start_recovers(self):
        self.failure=True
        with self.assertRaisesRegex(RuntimeError,"simulated start"):
            runtime.prepare(["1.1.1.1"])
        self.assertFalse(self.active)
        self.assertTrue(self.mask.is_symlink())
        self.assertEqual(self.stock.read_bytes(),b"[www]\n")

    def test_restore_preserves_sites(self):
        runtime.prepare(["1.1.1.1"])
        site=self.pools/"vps-site-example.conf"
        site.write_bytes(b"site")
        with self.assertRaisesRegex(RuntimeError,"hosting pools exist"):
            runtime.restore()
        self.assertTrue(self.active)
        self.assertEqual(site.read_bytes(),b"site")


if __name__=="__main__":
    unittest.main()
