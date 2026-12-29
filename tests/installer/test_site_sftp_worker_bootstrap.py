import json,os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from install_sftp_worker import smoke_verified,FLAGS

@unittest.skipUnless(os.name=='posix','POSIX proof fixture')
class BootstrapProofTests(unittest.TestCase):
    def test_requires_complete_smoke_and_no_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(RuntimeError):smoke_verified(root)
            folder=root/'4a1be4bf-8a33-4511-82fa-e9b6ce567193';folder.mkdir(mode=0o700);p=folder/'report.json'
            value={'status':'done',**{flag:True for flag in FLAGS}};p.write_text(json.dumps(value));p.chmod(0o600)
            self.assertTrue(smoke_verified(root))
            (folder/'fixture.sqlite3').touch()
            with self.assertRaises(RuntimeError):smoke_verified(root)
            (folder/'fixture.sqlite3').unlink();p.write_text(json.dumps({**value,'cross_denied':False}))
            with self.assertRaises(RuntimeError):smoke_verified(root)

    def test_recovered_is_not_success_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'4a1be4bf-8a33-4511-82fa-e9b6ce567193';folder.mkdir(mode=0o700)
            p=folder/'report.json';p.write_text(json.dumps({'status':'recovered','rollback_proven':True,'fixtures_retired':True}));p.chmod(0o600)
            (folder/'recovered.sqlite3').touch()
            with self.assertRaises(RuntimeError):smoke_verified(root)
            passed=root/'4a1be4bf-8a33-4511-82fa-e9b6ce567194';passed.mkdir(mode=0o700)
            p=passed/'report.json';p.write_text(json.dumps({'status':'done',**{flag:True for flag in FLAGS}}));p.chmod(0o600)
            self.assertTrue(smoke_verified(root))
