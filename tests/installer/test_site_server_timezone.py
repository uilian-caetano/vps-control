import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_server_timezone import inspect,approval,ZONE

class TimezoneTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.root=self.base/'zoneinfo';self.root.mkdir()
        (self.root/'America').mkdir();(self.root/'Etc').mkdir()
        (self.root/'America/Sao_Paulo').write_bytes(b'TZif-brasil')
        (self.root/'Etc/UTC').write_bytes(b'TZif-utc')
        (self.root/'UTC').symlink_to('Etc/UTC')
        self.local=self.base/'localtime';self.text=self.base/'timezone'
    def proof(self):return inspect(zone_root=self.root,localtime=self.local,timezone=self.text,owner=os.geteuid())
    def test_symlink_alias_and_target(self):
        self.local.symlink_to('zoneinfo/UTC');self.text.write_text('Etc/UTC\n')
        prior=self.proof();self.assertEqual(prior['current'],'UTC');self.assertFalse(prior['ready'])
        self.local.unlink();self.local.symlink_to('zoneinfo/America/Sao_Paulo');self.text.write_text(ZONE+'\n')
        new=self.proof();self.assertTrue(new['ready']);self.assertNotEqual(approval(prior),approval(new))
    def test_copy_and_no_text(self):
        self.local.write_bytes(b'TZif-utc')
        with self.assertRaises(ValueError):self.proof()
        self.text.write_text('Etc/UTC\n');self.assertEqual(self.proof()['kind'],'copy')
    def test_drift_and_bad_target(self):
        self.local.symlink_to('zoneinfo/UTC');self.text.write_text(ZONE)
        with self.assertRaises(ValueError):self.proof()
        self.text.unlink();self.local.unlink();self.local.symlink_to('/etc/passwd')
        with self.assertRaises(ValueError):self.proof()
    def test_approval_fail_closed(self):
        self.local.symlink_to('zoneinfo/UTC')
        p=self.proof()
        with self.assertRaises(ValueError):approval({**p,'desired':'Etc/UTC'})
        with self.assertRaises(ValueError):approval({**p,'ready':True})

if __name__=='__main__':unittest.main()
