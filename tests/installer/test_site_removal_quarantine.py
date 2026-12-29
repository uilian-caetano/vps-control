import os
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_removal_quarantine import no_nested_mounts,decode_mount_path,quarantine
from site_publication_plan import PublicationTarget
from site_specs import SiteSpec

class MountTests(unittest.TestCase):
    def test_nested_mounts_refused(self):
        source="/srv/vps-control/sites/sample"
        no_nested_mounts(source,"20 1 0:1 / / rw - tmpfs tmpfs rw\n21 20 0:2 / /srv/vps-control/sites/other rw - tmpfs tmpfs rw")
        for value in (source,source+"/public",source+"/data\\040private"):
            with self.assertRaises(RuntimeError):no_nested_mounts(source,"21 20 0:2 / "+value+" rw - tmpfs tmpfs rw")
        self.assertEqual(decode_mount_path("/srv/data\\040private"),"/srv/data private")

@unittest.skipUnless(os.name=="posix" and os.geteuid()==0,"root Linux descartavel")
class QuarantineTests(unittest.TestCase):
    def test_move_only_target_without_following_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            parent=Path(temp);sites=parent/"sites";sites.mkdir();root=parent/"quarantine"
            source=sites/"sample";source.mkdir(mode=0o750);public=source/"public";public.mkdir(mode=0o750)
            for path in (source,public):os.chown(path,12345,12345)
            other=sites/"other";other.mkdir();external=other/"keep.txt";external.write_text("preserve")
            (public/"outside").symlink_to(external);(public/"index.html").write_text("sample")
            site=SiteSpec("sample","sample.test",local=True);target=PublicationTarget(1,100,site,(site.domain,))
            result=quarantine(target,12345,12345,"4a1be4bf-8a33-4511-82fa-e9b6ce567193",sites=sites,root=root,mountinfo="20 1 0:1 / / rw - tmpfs tmpfs rw")
            moved=Path(result["destination"])
            self.assertFalse(source.exists());self.assertEqual((moved/"public/index.html").read_text(),"sample")
            self.assertTrue((moved/"public/outside").is_symlink());self.assertEqual(external.read_text(),"preserve")
            self.assertEqual(moved.parent.stat().st_mode&0o777,0o700)
