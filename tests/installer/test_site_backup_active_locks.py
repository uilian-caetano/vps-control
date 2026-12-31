import os,sys,tempfile,fcntl,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_active_locks import lock_rows
from site_hosting_transaction import TransactionError

class Tests(unittest.TestCase):
    def test_exact_native_locks(self):
        ids=[[os.makedev(1,5),i] for i in (10,11,12)]
        raw="\n".join(f"{i}: POSIX ADVISORY WRITE 321 01:05:{ino} 0 EOF" for i,(_,ino) in enumerate(ids))
        self.assertTrue(lock_rows(raw,321,ids))
        for invalid in (raw.replace("WRITE","READ"),raw.replace("321","322"),raw.replace("EOF","100"),raw.replace("POSIX","FLOCK"),"\n".join(raw.splitlines()[:2])):
            with self.assertRaises(TransactionError):lock_rows(invalid,321,ids)
    def test_real_proc_locks_before_after(self):
        with tempfile.TemporaryDirectory() as folder:
            fds=[];ids=[]
            try:
                for n in range(3):
                    fd=os.open(Path(folder)/str(n),os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600);fds.append(fd)
                    fcntl.lockf(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);i=os.fstat(fd);ids.append([i.st_dev,i.st_ino])
                data=Path("/proc/locks").read_text()
                if not any(str(i[1]) in data for i in ids):self.skipTest("host proc hides namespace locks; real CI required")
                self.assertTrue(lock_rows(data,os.getpid(),ids))
                fcntl.lockf(fds[0],fcntl.LOCK_UN)
                with self.assertRaises(TransactionError):lock_rows(Path("/proc/locks").read_text(),os.getpid(),ids)
            finally:
                for fd in fds:os.close(fd)

    def test_review_and_hosting_proofs_are_not_interchangeable(self):
        from site_backup_active_locks import prove,prove_review,HOSTING,REVIEW
        record={"pid":1,"start":2,"boot":"synthetic","unit":REVIEW,"locks":[]}
        with self.assertRaises(TransactionError):prove(record)
        with self.assertRaises(TransactionError):prove_review({**record,"unit":HOSTING})
