import os,sys,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import site_backup_maintenance as maintenance
from site_backup_maintenance import tmpfs
from site_backup_cleanup_worker import clean_tree
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_tmpfs_no_swap(self):
        mount='36 25 0:32 / /run rw,nosuid,nodev - tmpfs tmpfs rw,size=1048576k\n'
        swaps='Filename Type Size Used Priority\n'
        self.assertTrue(tmpfs('/run/vps-control-site-backup',mount,swaps))
        for mt,sw in [(mount.replace('tmpfs','ext4'),swaps),(mount,swaps+'/swap file 4 0 -2\n'),
                      (mount+'37 36 8:1 / /run/vps-control-site-backup rw - ext4 /dev/test rw\n',swaps)]:
            with self.assertRaises(TransactionError):tmpfs('/run/vps-control-site-backup',mt,sw)
    def test_cleanup_exact_private_tree(self):
        with tempfile.TemporaryDirectory() as name:
            parent=Path(name);stage=parent/'stage';stage.mkdir(mode=0o700);outside=parent/'outside';outside.write_text('keep')
            (stage/'public').mkdir(mode=0o700);(stage/'public'/'file').write_text('synthetic')
            fd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:clean_tree(fd,os.geteuid(),os.fstat(fd).st_dev)
            finally:os.close(fd)
            self.assertEqual(list(stage.iterdir()),[])
            self.assertEqual(outside.read_text(),'keep')
            (stage/'link').symlink_to(outside)
            fd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                with self.assertRaises(TransactionError):clean_tree(fd,os.geteuid(),os.fstat(fd).st_dev)
            finally:os.close(fd)
            self.assertEqual(outside.read_text(),'keep')
    def test_atomic_no_overwrite_candidate_is_preserved(self):
        with tempfile.TemporaryDirectory() as name:
            parent=Path(name);archives=parent/'archives';archives.mkdir();folder=parent/'job';folder.mkdir()
            runtime=maintenance.Runtime.__new__(maintenance.Runtime)
            runtime.folder=folder;runtime.candidate=folder/'candidate.enc';runtime.candidate.write_bytes(b'candidate')
            i=runtime.candidate.stat();runtime.cipher_id=(i.st_dev,i.st_ino)
            runtime.verify_candidate=lambda *_:True
            target=archives/('a'*64+'.enc');target.write_bytes(b'prior')
            with patch.object(maintenance,'ARCHIVES',archives):
                with self.assertRaises(FileExistsError):runtime.commit_candidate({}, {'archive_id':'a'*64})
            self.assertEqual(target.read_bytes(),b'prior')
            self.assertEqual(runtime.candidate.read_bytes(),b'candidate')
if __name__=='__main__':unittest.main()

class DedicatedContextTests(unittest.TestCase):
    def test_stable_policy_reproof_each_invocation(self):
        m=1024*1024
        with patch.object(maintenance,'prove_cgroup',side_effect=[{'maximum':256*m,'current':5*m},{'maximum':256*m,'current':8*m}]), patch.object(maintenance,'stage_identity',side_effect=[(1,2),(3,4)]):
            a,ai=maintenance.dedicated_context(m)
            b,bi=maintenance.dedicated_context(m)
            self.assertEqual(a,b)
            self.assertNotEqual(ai,bi)

    def test_refuses_insufficient_memory_before_stage(self):
        m=1024*1024
        with patch.object(maintenance,'prove_cgroup',return_value={'maximum':128*m,'current':120*m}),patch.object(maintenance,'stage_identity') as mount:
            with self.assertRaises(TransactionError):maintenance.dedicated_context(m)
            mount.assert_not_called()
