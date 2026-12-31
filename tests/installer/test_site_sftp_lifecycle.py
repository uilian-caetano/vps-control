import base64,json,os,struct,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_specs import SiteSpec
from site_sftp_registry import change
from site_sftp_store import read_registry,commit_registry
from site_sftp_lifecycle import coordinator

JOB='4a1be4bf-8a33-4511-82fa-e9b6ce567193';JOB2='4a1be4bf-8a33-4511-82fa-e9b6ce567194'
def key(byte):return 'ssh-ed25519 '+base64.b64encode(struct.pack('>I',11)+b'ssh-ed25519'+struct.pack('>I',32)+byte*32).decode()

@unittest.skipUnless(os.name=='posix','POSIX transaction fixture')
class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.state=Path(self.temp.name);self.site=SiteSpec('alpha','alpha.test',local=True);self.one=change([],self.site,1001,1001,key(b'a'));self.runtime=Mock()
    def test_commit_only_after_verify(self):
        def switched(old,new,txn):self.assertEqual(read_registry(self.state),old)
        self.runtime.switch.side_effect=switched;self.assertEqual(coordinator(self.state,[],self.one,JOB,self.runtime),{'status':'done','changed':True});self.assertEqual(read_registry(self.state),self.one)
        self.assertEqual(json.loads((self.state/'transactions'/JOB/'lifecycle.json').read_text())['status'],'done')
        self.runtime.restore.assert_not_called()
    def test_partial_failure_restores_and_no_replay(self):
        self.runtime.switch.side_effect=RuntimeError('synthetic');with_fail=lambda:coordinator(self.state,[],self.one,JOB,self.runtime)
        with self.assertRaises(RuntimeError):with_fail()
        self.assertEqual(read_registry(self.state),[]);self.runtime.restore.assert_called_once();self.assertEqual(json.loads((self.state/'transactions'/JOB/'lifecycle.json').read_text())['status'],'rolled_back')
        with self.assertRaises(OSError):with_fail()
        self.runtime.switch.assert_called_once()
    def test_rollback_failure_blocks_following_jobs(self):
        self.runtime.switch.side_effect=RuntimeError('synthetic');self.runtime.restore.side_effect=RuntimeError('unknown')
        with self.assertRaisesRegex(RuntimeError,'revisao'):coordinator(self.state,[],self.one,JOB,self.runtime)
        self.assertEqual(json.loads((self.state/'transactions'/JOB/'lifecycle.json').read_text())['status'],'review')
        with self.assertRaisesRegex(RuntimeError,'revisao'):coordinator(self.state,[],self.one,JOB2,self.runtime)
        self.runtime.switch.assert_called_once()
