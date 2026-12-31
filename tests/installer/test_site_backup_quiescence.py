import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_quiescence import require_only_uid_process,process_start
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.proc=Path(tmp.name)
    def add(self,pid,uids,start=100):
        p=self.proc/str(pid);p.mkdir();(p/'status').write_text('Name:\tfixture\nUid:\t'+'\t'.join(str(x) for x in uids)+'\n')
        fields=['S']+['0']*18+[str(start)]+['0']*3
        (p/'stat').write_text(str(pid)+' (a strange ) process) '+' '.join(fields)+'\n')
        return p
    def test_idle_and_worker_identity(self):
        self.add(10,[0]*4)
        self.assertTrue(require_only_uid_process(1234,proc=self.proc))
        p=self.add(11,[1234]*4)
        self.assertEqual(process_start(p),100)
        self.assertTrue(require_only_uid_process(1234,(11,100),proc=self.proc))
        for worker in (None,(11,101),(12,100)):
            with self.assertRaises(TransactionError):require_only_uid_process(1234,worker,proc=self.proc)
    def test_multiple_or_mixed_uid_rejected(self):
        self.add(10,[1234]*4);self.add(11,[1234,0,1234,1234])
        with self.assertRaises(TransactionError):require_only_uid_process(1234,(10,100),proc=self.proc)
        with self.assertRaises(TransactionError):require_only_uid_process(1234,(11,100),proc=self.proc)
    def test_unknown_proc_fails_closed(self):
        p=self.add(10,[1234]*4);(p/'status').write_text('Name: fixture')
        with self.assertRaises(TransactionError):require_only_uid_process(1234,proc=self.proc)
if __name__=='__main__':unittest.main()
