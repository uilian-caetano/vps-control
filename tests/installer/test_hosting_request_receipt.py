import json,os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"agent/src"))
from hosting_request_receipt import read_exact,retire
class Tests(unittest.TestCase):
    def setup_case(self,base):
        q=base/"queue";q.mkdir();p=q/"a.hosting-request"
        p.write_text('{"action":"backup-site-plan"}');p.chmod(0o600)
        private=base/"retired";private.mkdir(mode=0o700)
        params,receipt=read_exact(p,os.getuid(),lambda params:params=={"action":"backup-site-plan"})
        return p,private,receipt
    def test_verified_request_retired(self):
        with tempfile.TemporaryDirectory() as d:
            p,private,receipt=self.setup_case(Path(d))
            self.assertTrue(retire(p,receipt,private,owner=os.getuid()))
            self.assertFalse(p.exists());self.assertEqual(list(private.iterdir()),[])
    def test_replacement_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p,private,receipt=self.setup_case(Path(d))
            p.rename(p.with_suffix(".old"));p.write_text('{"action":"other"}');p.chmod(0o600)
            with self.assertRaises(ValueError):retire(p,receipt,private,owner=os.getuid())
            row=json.loads((private/p.name/'receipt.json').read_text())
            self.assertEqual((p.parent/row['queue_entry']/'request').read_text(),'{"action":"other"}')
            self.assertTrue(p.with_suffix(".old").exists())
    def test_insecure_or_symlink_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p,private,_=self.setup_case(Path(d))
            p.chmod(0o644)
            with self.assertRaises(ValueError):read_exact(p,os.getuid(),lambda _:True)
            outside=p.with_suffix(".old");p.rename(outside);p.symlink_to(outside)
            with self.assertRaises(OSError):read_exact(p,os.getuid(),lambda _:True)
if __name__=="__main__":unittest.main()
