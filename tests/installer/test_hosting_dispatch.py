import os,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
from hosting_dispatch import destination,dispatch,exclusive
class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.lock=Path(self.tmp.name)/"dispatch.lock";self.job=Path(self.tmp.name)/"synthetic.hosting-request"
        self.reader=Mock(return_value={"action":"backup-site-apply"})
        self.processor=Mock();self.invalid=Mock()
    def run_role(self,role):
        return dispatch(self.job,12,role,reader=self.reader,processor=self.processor,invalid=self.invalid,
                        lock=self.lock,lock_uid=os.getuid())
    def test_exact_role_and_parsed_object(self):
        self.assertEqual(self.run_role("hosting"),"other");self.processor.assert_not_called()
        self.assertEqual(self.run_role("backup"),"processed")
        self.processor.assert_called_once_with(self.job,12,self.reader.return_value)
        self.assertEqual(destination({"action":"backup-status"}),"hosting")
    def test_pending_lock_refuses_both_workers(self):
        with exclusive(self.lock,uid=os.getuid()) as lock:
            self.assertTrue(lock)
            self.assertEqual(self.run_role("backup"),"busy");self.assertEqual(self.run_role("hosting"),"busy")
        self.reader.assert_not_called();self.processor.assert_not_called()
    def test_invalid_only_hosting_worker(self):
        self.reader.side_effect=ValueError("invalid")
        self.assertEqual(self.run_role("backup"),"other")
        self.invalid.assert_not_called()
        self.assertEqual(self.run_role("hosting"),"invalid");self.invalid.assert_called_once_with(self.job)
    def test_link_and_unsafe_mode_refused(self):
        other=Path(self.tmp.name)/"other";other.write_text("sentinel");self.lock.symlink_to(other)
        with self.assertRaises(OSError):self.run_role("backup")
        self.assertEqual(other.read_text(),"sentinel")
        self.lock.unlink();self.lock.write_text("");self.lock.chmod(0o666)
        with self.assertRaises(ValueError):self.run_role("hosting")
if __name__=="__main__":unittest.main()
