import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_optional_database_inventory import configured_reservations,require_unassigned,stock_absent,record_for,managed_reservations
from site_publication_plan import PublicationTarget
from site_specs import SiteSpec
from site_hosting_transaction import journal

TARGET=PublicationTarget(1,20,SiteSpec('sample','example.com'),('example.com',),'php')
def absent(_):return {'LoadState':'not-found','ActiveState':'inactive'}

class DBInventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.registry=self.root/'registry';self.config=self.root/'config';self.units=self.root/'units';self.run=self.root/'run'
        for p in (self.registry,self.config,self.units,self.run):p.mkdir(mode=0o700)
    def calculate(self,**kw):
        args=dict(registry=self.registry,config=self.config,units=self.units,run=self.run,reader=absent,loaded=lambda:set(),port_check=lambda:True)
        args.update(kw)
        return configured_reservations(None,**args)
    def test_empty_proved_inventory(self):
        self.assertEqual(self.calculate(),0)
        self.assertTrue(require_unassigned('sample',registry=self.registry,config=self.config,units=self.units,run=self.run,reader=absent))
    def test_port_refusal_and_alias_stability(self):
        with self.assertRaises(RuntimeError):self.calculate(port_check=lambda:False)
        other=PublicationTarget(1,20,TARGET.site,('alias.example.com','example.com'),'php')
        self.assertEqual(record_for(TARGET,(1001,1001)),record_for(other,(1001,1001)))
        self.assertNotEqual(record_for(TARGET,(1001,1001)),record_for(TARGET,(1002,1002)))
    def test_legacy_no_managed_boundary_preserves_budget(self):
        self.registry.rmdir();self.config.rmdir()
        args=dict(registry=self.registry,config=self.config,units=self.units,run=self.run,proof=lambda *a,**kw:64)
        self.assertEqual(managed_reservations(None,**args),0)
        (self.run/'vps-redis-sample').mkdir()
        self.assertEqual(managed_reservations(None,**args),64)
    def test_unknown_stock_never_zero(self):
        with self.assertRaises(RuntimeError):stock_absent(lambda _: {'LoadState':'loaded','ActiveState':'active'})
        with self.assertRaises(RuntimeError):stock_absent(lambda _: {'LoadState':'loaded','ActiveState':'inactive'})
    def test_orphan_configs_and_cache_removal_block(self):
        file=self.config/'sample.conf';file.write_text('unknown')
        with self.assertRaises(RuntimeError):self.calculate()
        with self.assertRaises(RuntimeError):require_unassigned('sample',registry=self.registry,config=self.config,units=self.units,run=self.run,reader=absent)
    def test_complete_registry_charges_full_limit(self):
        journal(self.registry/'sample.json',record_for(TARGET,(1001,1001)),initial=True)
        (self.config/'sample.conf').touch();(self.units/'vps-redis-sample.service').touch();(self.run/'vps-redis-sample').mkdir()
        with patch('site_optional_database_inventory.snapshot',return_value=(TARGET,'active',set())):
            self.assertEqual(self.calculate(loaded=lambda:{'vps-redis-sample.service'},proof=lambda *a,**kw:64),64)
            with self.assertRaises(RuntimeError):self.calculate(loaded=lambda:{'vps-redis-sample.service'},proof=lambda *a,**kw:0)
        with self.assertRaises(RuntimeError):self.calculate()

if __name__=='__main__':unittest.main()
