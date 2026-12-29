import sys,unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_mount import mount_record,verify_mount,mountinfo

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

    def test_use_host_mount_namespace_for_service_proof(self):
        host="60 30 202:3 /srv/sites/a/public /srv/sftp/a/public rw,nosuid,nodev,noexec - ext4 /dev/x rw\n"
        own=host.replace("60 30","340 313")+host.replace("60 30","324 323")
        data={"/proc/1/comm":"systemd\n","/proc/1/mountinfo":host,"/proc/self/mountinfo":own}
        with patch.object(Path,"read_text",autospec=True,side_effect=lambda path,**kw:data[str(path)]):
            self.assertEqual(mount_record(mountinfo(),"/srv/sftp/a/public")["id"],60)
            with self.assertRaises(RuntimeError):mount_record(own,"/srv/sftp/a/public")
            data["/proc/1/mountinfo"]+=host
            with self.assertRaises(RuntimeError):mount_record(mountinfo(),"/srv/sftp/a/public")
