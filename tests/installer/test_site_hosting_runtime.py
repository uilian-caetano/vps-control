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

    def test_verified_pool_budget_mixed_and_fail_closed(self):
        import activate_hosting_site as hosting
        import site_publication_inventory as snapshot_module
        import sqlite3
        from site_publication_plan import PublicationTarget,SiteSpec
        from site_removal_public import expected_dns
        from site_hosting_plan import plan
        from site_publication_runner import rollback_record
        pool=self.pools;state=self.state;state.mkdir(mode=0o700)
        (pool/runtime.IDLE_NAME).write_bytes(runtime.IDLE);(pool/runtime.IDLE_NAME).chmod(0o644)
        targets={}
        for index,slug,count in ((1,"alpha",2),(2,"bravo",1)):
            site=SiteSpec(slug,slug+".example.net");target=PublicationTarget(index,10,site,(site.domain,))
            targets[slug]=target
            ips={"8.8.8.8"};candidate=plan(site,[site.domain],ips,expected_dns(target,ips),set(),workers=count)
            record=rollback_record(candidate);record["status"]="active"
            path=state/(slug+".json");path.write_text(json.dumps(record));path.chmod(0o600)
            file=pool/("vps-site-"+slug+".conf");file.write_text(candidate["files"]["etc/php/8.4/fpm/pool.d/"+file.name]);file.chmod(0o644)
        def connect(*args):
            db=sqlite3.connect(":memory:");db.execute("CREATE TABLE sites(slug,state,local_only)")
            db.executemany("INSERT INTO sites VALUES(?, 'active', 0)",[(name,) for name in targets]);db.commit();return db
        # Only canonical pools plus the disabled idle fixture participate.
        self.stock.unlink()
        with patch.object(hosting.inventory,"safe_database"),patch.object(hosting.inventory,"connect",connect),patch.object(snapshot_module,"snapshot",lambda db,slug:(targets[slug],"active",set())):
            self.assertEqual(hosting.active_worker_budget(ips,pool_dir=pool,state=state),3)
            # A verified Python socket has no PHP pool, but consumes its full
            # configured limit in the shared budget.
            import site_python_runtime
            py=SiteSpec("python-site","python.example.net")
            targets[py.slug]=PublicationTarget(3,10,py,(py.domain,),"python-wsgi")
            with patch.object(site_python_runtime,"configured_budget",return_value=[192]):
                self.assertEqual(hosting.hosting_budget(ips,pool_dir=pool,state=state),(3,[192]))
                import site_optional_database_host_inventory as optional
                from site_optional_database_budget import OptionalBudget
                with patch.object(optional,"managed_budget",return_value=OptionalBudget(64,350)):
                    self.assertEqual(hosting.hosting_capacity_inventory(ips,pool_dir=pool,state=state),(3,[192],OptionalBudget(64,350)))
                    self.assertEqual(hosting.hosting_capacity_budget(ips,pool_dir=pool,state=state),(3,[192],414))
            with self.assertRaises(RuntimeError):hosting.active_worker_budget(ips,pool_dir=pool,state=state)
            targets.pop(py.slug)

            unwanted=pool/"unknown.conf";unwanted.write_text("[unknown]\n")
            with self.assertRaises(RuntimeError):hosting.active_worker_budget(ips,pool_dir=pool,state=state)
            unwanted.unlink();(pool/"vps-site-bravo.conf").write_text("[altered]\n")
            with self.assertRaises(RuntimeError):hosting.active_worker_budget(ips,pool_dir=pool,state=state)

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
