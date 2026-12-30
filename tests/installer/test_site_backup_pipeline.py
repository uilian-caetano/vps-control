import os,sys,unittest,subprocess
from unittest.mock import Mock,patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_pipeline import admission,limits,receipt,wait_ready,poll_child
from site_hosting_transaction import TransactionError
from site_backup_cgroup import ChildDisappeared
import time
class Tests(unittest.TestCase):
    def test_cgroup_exit_before_waitpid_reproves_idle(self):
        proc=Mock(pid=12345,returncode=None)
        def wait(**kwargs):
            proc.returncode=0;return 0
        proc.wait.side_effect=wait
        proc.poll.side_effect=lambda:proc.returncode
        guard=Mock(side_effect=[ChildDisappeared({proc.pid}),True])
        with patch('site_backup_pipeline.process_start',return_value=42),patch('site_backup_pipeline.require_only_uid_process') as proof:
            poll_child(proc,1001,deadline=time.monotonic()+1,guard=guard)
        proc.wait.assert_called_once()
        self.assertEqual(guard.call_args_list[-1].args,({},))
        self.assertEqual(proof.call_args_list[-1].args,(1001,))

    def test_missing_child_still_running_or_unknown_member_refused(self):
        for err in (ChildDisappeared({12345}),TransactionError('unexpected child')):
            proc=Mock(pid=12345,returncode=None);proc.poll.return_value=None
            proc.wait.side_effect=subprocess.TimeoutExpired('fixture',.25)
            with patch('site_backup_pipeline.process_start',return_value=42),patch('site_backup_pipeline.require_only_uid_process'):
                with self.assertRaises(TransactionError):
                    poll_child(proc,1001,deadline=time.monotonic()+1,guard=Mock(side_effect=err))
            if not isinstance(err,ChildDisappeared):proc.wait.assert_not_called()
    def test_capacity_reserve(self):
        m=1024*1024
        self.assertEqual(limits(m),(9*m,10*m))
        self.assertEqual(admission(m,600*1024,20*m,25*m,workers=1,python_mib=0,optional_mib=0),(9*m,10*m))
        for args in [(m,300*1024,20*m,25*m),(m,600*1024,1*m,25*m),(m,600*1024,20*m,1*m)]:
            with self.assertRaises(TransactionError):admission(*args,workers=1,python_mib=0,optional_mib=0)
    def test_private_receipt(self):
        r,w=os.pipe()
        try:
            os.write(w,b'ready\n{"files":1}\n');os.close(w);w=None
            wait_ready(r,time.monotonic()+1);self.assertEqual(receipt(r),{'files':1})
        finally:
            os.close(r)
            if w is not None:os.close(w)
    def test_refuses_child_failure_instead_of_readiness(self):
        r,w=os.pipe();os.close(w)
        try:
            with self.assertRaises(TransactionError):wait_ready(r,time.monotonic()+1)
        finally:os.close(r)
if __name__=='__main__':unittest.main()
