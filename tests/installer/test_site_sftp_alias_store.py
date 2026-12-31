import os,sys,tempfile,unittest,fcntl,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from test_site_sftp_alias_startup import OLD,NEW,G0,G1,O,N,JOB_ID,RELEASE,OWNER
from site_sftp_alias_startup import intent
from site_sftp_alias_store import Store,snapshot
from site_sftp_alias_lock_proof import file_ids,lock_rows,normalize_maintenance
from site_hosting_transaction import TransactionError

E=(RuntimeError,ValueError)

class GenerationStore(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.live=True
        self.store=Store(self.path,lambda:self.live)
        self.p=intent(G0,G1,JOB_ID,OWNER,"forward",RELEASE,O,N)

    def test_commit_and_rotation(self):
        initial=self.store.initialize(OLD,lambda records:records==OLD)
        self.assertEqual(initial,snapshot(G0))
        pending=self.store.begin(initial,self.p,lambda p:p==self.p)
        self.assertEqual(self.store.read(),pending)
        self.assertEqual(self.store.path.stat().st_mode&0o777,0o600)
        self.assertEqual(self.store.finish(pending,NEW,lambda p,g:p==self.p and g==G1),snapshot(G1))

    def test_interrupted_pending_not_discarded(self):
        initial=self.store.initialize(OLD,lambda _:True)
        pending=self.store.begin(initial,self.p,lambda _:True)
        # Simulate process restart: a read alone never finishes the intent.
        self.assertEqual(Store(self.path,lambda:True).read(),pending)
        for fn in (lambda:self.store.initialize(OLD,lambda _:True),
                   lambda:self.store.begin(initial,self.p,lambda _:True),
                   lambda:self.store.finish(pending,OLD,lambda *_:True),
                   lambda:self.store.finish(pending,NEW,lambda *_:False)):
            with self.assertRaises(E):fn()
        self.assertEqual(self.store.read(),pending)

    def test_reverse_must_be_proven(self):
        initial=self.store.initialize(OLD,lambda _:True)
        pending=self.store.begin(initial,self.p,lambda _:True)
        with self.assertRaises(E):self.store.reverse(pending,lambda _:False)
        backwards=self.store.reverse(pending,lambda p:p==self.p)
        self.assertEqual(backwards["pending"]["direction"],"rollback")
        self.assertEqual(self.store.finish(backwards,OLD,lambda p,g:p["direction"]=="rollback" and g==G0),initial)

    def test_missing_proof_and_foreign_state(self):
        self.live=False
        with self.assertRaises(E):self.store.initialize(OLD,lambda _:True)
        self.assertFalse(self.store.path.exists())
        self.live=True
        initial=self.store.initialize(OLD,lambda _:True)
        self.store.path.chmod(0o644)
        with self.assertRaises(E):self.store.read()
        self.store.path.chmod(0o600)
        self.live=False
        with self.assertRaises(E):self.store.begin(initial,self.p,lambda _:True)
        self.assertEqual(self.store.read(),initial)

    def test_link_refused(self):
        outside=self.path/"foreign";outside.write_text("foreign")
        self.store.path.symlink_to(outside)
        with self.assertRaises(OSError):self.store.read()
        self.assertEqual(outside.read_text(),"foreign")

class NativeFlock(unittest.TestCase):
    def test_live_kernel_locks_and_release(self):
        with tempfile.TemporaryDirectory() as folder:
            paths=tuple(Path(folder)/name for name in ("maintenance","account"))
            fds=[os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600) for path in paths]
            try:
                for fd in fds:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                ids=file_ids(paths,uid=os.geteuid())
                self.assertTrue(lock_rows(Path("/proc/locks").read_text(),os.getpid(),ids))
                with self.assertRaises(TransactionError):lock_rows(Path("/proc/locks").read_text(),os.getpid()+1,ids)
                fcntl.flock(fds[0],fcntl.LOCK_UN)
                with self.assertRaises(TransactionError):lock_rows(Path("/proc/locks").read_text(),os.getpid(),ids)
            finally:
                for fd in fds:os.close(fd)
    def test_legacy_lock_tightened_only_under_both_native_locks(self):
        with tempfile.TemporaryDirectory() as folder:
            paths=tuple(Path(folder)/name for name in ("maintenance","account"))
            fds=[os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600) for path in paths]
            try:
                os.fchmod(fds[0],0o644)
                fcntl.flock(fds[0],fcntl.LOCK_EX|fcntl.LOCK_NB)
                kwargs={"maintenance":paths[0],"account":paths[1],"uid":os.geteuid()}
                before=paths[0].stat()
                with self.assertRaises(TransactionError):normalize_maintenance(fds[0],**kwargs)
                self.assertEqual(paths[0].stat().st_mode&0o777,0o644)
                fcntl.flock(fds[1],fcntl.LOCK_EX|fcntl.LOCK_NB)
                self.assertTrue(normalize_maintenance(fds[0],**kwargs))
                after=paths[0].stat()
                self.assertEqual((before.st_dev,before.st_ino),(after.st_dev,after.st_ino))
                self.assertEqual(after.st_mode&0o777,0o600)
                self.assertTrue(normalize_maintenance(fds[0],**kwargs))
                for bad in (0o664,0o640,0o666,0o1600):
                    os.fchmod(fds[0],bad)
                    with self.assertRaises(TransactionError):normalize_maintenance(fds[0],**kwargs)
                    self.assertEqual(paths[0].stat().st_mode&0o7777,bad)
                os.fchmod(fds[0],0o644)
                os.fchmod(fds[1],0o644)
                with self.assertRaises(TransactionError):normalize_maintenance(fds[0],**kwargs)
                self.assertEqual(paths[0].stat().st_mode&0o777,0o644)
                os.fchmod(fds[1],0o600)
                with self.assertRaises(TransactionError):normalize_maintenance(fds[1],**kwargs)
            finally:
                for fd in fds:os.close(fd)
    def test_waiter_not_accepted(self):
        ids=[(os.makedev(0,7),11),(os.makedev(0,8),12)]
        rows="1: FLOCK ADVISORY WRITE 99 00:07:11 0 EOF\n2: -> FLOCK ADVISORY WRITE 99 00:08:12 0 EOF\n"
        with self.assertRaises(TransactionError):lock_rows(rows,99,ids)
