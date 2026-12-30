import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_vendor import tree_proof,VENDOR,CONFIG,package_paths,PACKAGES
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
    def test_exact_candidate_does_not_change_vendor_digest(self):
        from site_mariadb_contract import CONFIG as MANAGED
        from site_mariadb_host_transaction import CONFIG as BODY
        original=self.proof()
        p=self.path(Path(MANAGED));p.write_text(BODY);p.chmod(0o644)
        with self.assertRaises(TransactionError):self.proof()
        self.assertEqual(original,tree_proof(self.allowed,base=self.base,owner=os.geteuid(),candidate=True))
        p.write_text('external')
        with self.assertRaises(TransactionError):tree_proof(self.allowed,base=self.base,owner=os.geteuid(),candidate=True)
    def test_generated_legacy_client_config_restricted(self):
        p=self.path(CONFIG/'debian.cnf')
        p.write_text('[client]\nhost=localhost\nuser=root\n[mysql_upgrade]\nhost=localhost\nuser=root\n');p.chmod(0o600)
        self.assertGreater(self.proof()['entries'],0)
        p.write_text(p.read_text()+'password=unexpected\n')
        with self.assertRaises(TransactionError):self.proof()
    def test_package_listing_one_package_at_a_time(self):
        from types import SimpleNamespace
        calls=[]
        def run(args,**kwargs):
            self.assertEqual(len(args),3)
            calls.append(args[2])
            return SimpleNamespace(stdout=str(VENDOR)+'\n'+str(CONFIG/'mariadb.cnf')+'\n')
        self.assertIn(VENDOR,package_paths(runner=run))
        self.assertEqual(calls,list(PACKAGES))
    def test_vendor_unrecorded_refused(self):
        self.allowed.remove(VENDOR)
        with self.assertRaises(TransactionError):self.proof()
if __name__=='__main__':unittest.main()
