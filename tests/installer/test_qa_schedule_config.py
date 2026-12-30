import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from github_qa_schedule_config import change_schedule
from github_qa_schedule import daily,default,next_check
from github_qa_auto_runtime import configure_runtime,read,read_schedule,marker,ENABLE_NAME,SCHEDULE_NAME

@unittest.skipUnless(os.name=='posix','protected state')
class ScheduleChangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.state=Path(self.tmp.name)
    def publish(self,path,value):
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value));tmp.chmod(0o640);os.replace(tmp,path)
    def enable(self):
        configure_runtime(self.state,True,self.publish,Mock(),Mock(),Mock(),now=100)
    def change(self,schedule,*,publish=None,check=None,confirm=True):
        return change_schedule(self.state,schedule,publish or self.publish,check or Mock(),confirm=confirm,now=200)
    def test_daily_and_back_to_interval(self):
        self.enable();check=Mock();schedule=daily('23:30')
        self.assertEqual(self.change(schedule,check=check)['next_check'],next_check(schedule,200))
        check.assert_called_once();self.assertTrue(marker(self.state/ENABLE_NAME));self.assertEqual(read_schedule(self.state),schedule)
        self.assertEqual(self.change(default())['next_check'],1100)
        self.assertTrue(marker(self.state/ENABLE_NAME))
    def test_disabled_remains_disabled(self):
        self.assertFalse(self.change(daily('23:30'))['enabled'])
        self.assertFalse(marker(self.state/ENABLE_NAME));self.assertEqual(read_schedule(self.state),daily('23:30'))
    def test_refused_preflight_does_not_mutate(self):
        self.enable();before=read(self.state);check=Mock(side_effect=RuntimeError('incompatible'))
        with self.assertRaises(RuntimeError):self.change(daily('23:30'),check=check)
        self.assertEqual(read(self.state),before);self.assertTrue(marker(self.state/ENABLE_NAME))
        with self.assertRaises(RuntimeError):self.change(daily('23:30'),confirm=False)
        self.assertFalse((self.state/SCHEDULE_NAME).exists())
    def test_sidecar_failure_never_reenables(self):
        self.enable()
        def failed(path,value):
            if path.name==SCHEDULE_NAME:raise OSError('disk')
            self.publish(path,value)
        with self.assertRaises(OSError):self.change(daily('23:30'),publish=failed)
        self.assertFalse(read(self.state)['enabled']);self.assertFalse(marker(self.state/ENABLE_NAME))
