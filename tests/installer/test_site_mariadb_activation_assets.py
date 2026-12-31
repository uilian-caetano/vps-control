import tempfile,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_activation_assets import Assets
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name);state=self.base/'state';state.mkdir(mode=0o700)
        for path in ('etc/mysql/mariadb.conf.d','etc/systemd/system','var/lib/vps-control-hosting'):
            (self.base/path).mkdir(parents=True,mode=0o700)
        self.assets=Assets(self.base,state/'assets.json','0'*32)
        self.marker={'version':1,'status':'active','baseline':{}}
        self.data=self.base/'var/lib/mysql';self.data.mkdir();(self.data/'persistent').write_bytes(b'preserve')
    def test_exact_prepare_commit_and_rollback(self):
        self.assertTrue(self.assets.prepare(fresh_verified=True))
        self.assertTrue(self.assets.commit_host(self.marker,proved=True))
        self.assertTrue(self.assets.rollback(service_stopped=True,expected_marker=self.marker))
        self.assertEqual((self.data/'persistent').read_bytes(),b'preserve')
        self.assertEqual(self.assets.read()['phase'],'rolled-back')
    def test_altered_or_unowned_refused_before_deletion(self):
        self.assets.prepare(fresh_verified=True)
        self.assets.paths['config'].write_text('external')
        with self.assertRaises(TransactionError):self.assets.rollback(service_stopped=True)
        self.assertTrue(self.assets.paths['dropin'].exists())
        self.assertEqual((self.data/'persistent').read_bytes(),b'preserve')
    def test_preexisting_empty_dirs_are_preserved(self):
        self.assets.paths['root'].mkdir(mode=0o700)
        sentinel=self.assets.paths['unitdir']/'other.service';sentinel.write_text('preserve')
        self.assets.prepare(fresh_verified=True)
        self.assets.rollback(service_stopped=True)
        self.assertTrue(self.assets.paths['root'].is_dir())
        self.assertTrue(self.assets.paths['unitdir'].is_dir())
        self.assertFalse(list(self.assets.paths['root'].iterdir()))
        self.assertEqual(sentinel.read_text(),'preserve')
    def test_unrecorded_directory_after_interruption_not_adopted(self):
        self.assets.preflight()
        self.assets._record({'version':1,'job':self.assets.job,'created':{},'prior_dirs':{'root':None,'unitdir':None},'phase':'preparing'},initial=True)
        self.assets.paths['root'].mkdir(mode=0o700)
        with self.assertRaises(TransactionError):self.assets.rollback(service_stopped=True)
        self.assertTrue(self.assets.paths['root'].is_dir())
    def test_unknown_file_preserved_and_fresh_required(self):
        with self.assertRaises(TransactionError):self.assets.prepare()
        self.assets.paths['config'].write_text('unowned')
        with self.assertRaises(TransactionError):self.assets.prepare(fresh_verified=True)
        self.assertEqual(self.assets.paths['config'].read_text(),'unowned')
if __name__=='__main__':unittest.main()
