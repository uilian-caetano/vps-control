import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_redis_lifecycle import activate,deactivate
from site_publication_plan import PublicationTarget
from site_specs import SiteSpec
from site_hosting_tls_transaction import read_record
from site_optional_database_plan import RedisPlan

TARGET=PublicationTarget(1,20,SiteSpec('sample','example.com'),('example.com',),'php')
IDENTITY=(1001,1001)
class RedisLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.registry=root/'registry';self.history=root/'history';self.config=root/'config';self.units=root/'units';self.run=root/'run'
        self.units.mkdir();self.run.mkdir()
        self.runtime=Mock(clean=Mock(return_value=True),preflight=Mock(return_value={'protected':'ok'}),
                          start=Mock(return_value=True),verify=Mock(return_value=64),protected=Mock(return_value=True),
                          stop=Mock(return_value=True),after_remove=Mock(return_value=True))
        self.kw=dict(confirm=True,runtime=self.runtime,registry=self.registry,history=self.history,config=self.config,units=self.units,run=self.run)
    def test_enable_disable_exact_only(self):
        self.assertEqual(activate(TARGET,IDENTITY,'a'*32,**self.kw),{'status':'done','socket':RedisPlan(TARGET.site).socket})
        self.assertEqual(read_record(self.registry/'sample.json')['status'],'active')
        self.assertEqual(deactivate(TARGET,IDENTITY,'b'*32,**self.kw),{'status':'done'})
        self.assertFalse((self.registry/'sample.json').exists());self.assertEqual(list(self.config.iterdir()),[])
        self.assertEqual(read_record(self.history/('b'*32+'.json'))['status'],'done')
    def test_failed_start_rolls_back_only_new_files(self):
        self.runtime.start.side_effect=RuntimeError('start')
        with self.assertRaisesRegex(RuntimeError,'recusado'):activate(TARGET,IDENTITY,'a'*32,**self.kw)
        self.assertFalse((self.registry/'sample.json').exists());self.assertEqual(list(self.config.iterdir()),[])
        self.assertEqual(read_record(self.history/('a'*32+'.json'))['status'],'rolled_back')
    def test_unknown_rollback_blocks_replay(self):
        self.runtime.start.side_effect=RuntimeError('start');self.runtime.stop.return_value=False
        with self.assertRaisesRegex(RuntimeError,'revisao'):activate(TARGET,IDENTITY,'a'*32,**self.kw)
        self.assertEqual(read_record(self.registry/'sample.json')['status'],'review')
        with self.assertRaises(RuntimeError):activate(TARGET,IDENTITY,'b'*32,**self.kw)

if __name__=='__main__':unittest.main()
