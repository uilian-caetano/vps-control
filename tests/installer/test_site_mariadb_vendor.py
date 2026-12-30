import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_vendor import tree_proof,VENDOR,CONFIG
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.base=Path(d.name)
        self.allowed={CONFIG,CONFIG/'mariadb.cnf',CONFIG/'mariadb.conf.d',CONFIG/'mariadb.conf.d/50-server.cnf',VENDOR}
        for p in ('etc/mysql/mariadb.conf.d','etc/alternatives','usr/lib/systemd/system'):
            self.path(Path('/'+p)).mkdir(parents=True,mode=0o700)
        for p in (CONFIG/'mariadb.cnf',CONFIG/'mariadb.conf.d/50-server.cnf',VENDOR):
            self.path(p).write_text('fixture\n')
        self.path(CONFIG/'my.cnf').symlink_to('/etc/alternatives/my.cnf')
        self.path(Path('/etc/alternatives/my.cnf')).symlink_to('/etc/mysql/mariadb.cnf')
    def path(self,p):return self.base/str(p).lstrip('/')
    def proof(self):return tree_proof(self.allowed,base=self.base,owner=os.geteuid())
    def test_exact_inventory_and_content_identity(self):
        a=self.proof();self.assertEqual(a,self.proof());self.path(VENDOR).write_text('changed\n')
        self.assertNotEqual(a,self.proof())
    def test_extra_config_refused(self):
        self.path(CONFIG/'mariadb.conf.d/99-external.cnf').write_text('outside\n')
        with self.assertRaises(TransactionError):self.proof()
    def test_unexpected_link_and_write_refused(self):
        p=self.path(CONFIG/'my.cnf');p.unlink();p.symlink_to('/tmp/untrusted')
        with self.assertRaises(TransactionError):self.proof()
        p.unlink();p.symlink_to('/etc/alternatives/my.cnf');self.path(VENDOR).chmod(0o666)
        with self.assertRaises(TransactionError):self.proof()
    def test_vendor_unrecorded_refused(self):
        self.allowed.remove(VENDOR)
        with self.assertRaises(TransactionError):self.proof()
if __name__=='__main__':unittest.main()
