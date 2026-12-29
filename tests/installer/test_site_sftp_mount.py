import sys,unittest,tempfile,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_mount import mount_record,verify_mount

class MountPolicyTests(unittest.TestCase):
    def test_exact_mountpoint_and_flags(self):
        info="101 1 8:1 /srv/sites/alpha/public /srv/sftp/alpha/public rw,nosuid,nodev,noexec - ext4 /dev/x rw\n"
        record=mount_record(info,"/srv/sftp/alpha/public")
        self.assertEqual(record["id"],101);self.assertIn("noexec",record["options"])
        self.assertIsNone(mount_record(info,"/srv/sftp/bravo/public"))
        with self.assertRaises(RuntimeError):mount_record(info+info,"/srv/sftp/alpha/public")
    @unittest.skipUnless(os.name=="posix","POSIX inode fixture")
    def test_reject_wrong_inode_even_with_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"source";target=Path(tmp)/"target";source.mkdir();target.mkdir()
            info=f"101 1 8:1 /source {target} rw,nosuid,nodev,noexec - ext4 /dev/x rw\n"
            with self.assertRaises(RuntimeError):verify_mount(source,target,info)
