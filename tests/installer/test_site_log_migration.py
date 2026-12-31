import sys,tempfile,unittest,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_log_migration import apply,restore,records,row_for,pending
from site_hosting_transaction import digest,journal,create
from site_hosting_tls_transaction import read_record

class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.root.chmod(0o700)
        self.site=SiteSpec("alpha","alpha.example.net")
        self.key="etc/php/8.4/fpm/pool.d/vps-site-alpha.conf"
        self.old=self.site.fpm_pool(workers=1).encode()
        self.new=self.site.fpm_pool(workers=1,private_logs=True).encode()
        self.record={"slug":"alpha","domains":["alpha.example.net"],"status":"active","enabled":"etc/nginx/sites-enabled/vps-site-alpha.conf","files":{self.key:digest(self.old),"etc/nginx/sites-available/vps-site-alpha.conf":"a"*64}}
        self.pool=self.root/"pool.conf";create(self.pool,self.old,0o644)
        self.http=self.root/"http.json";journal(self.http,self.record,initial=True)
        self.history=self.root/"history";self.history.mkdir(mode=0o700)
        self.folder=self.history/self.site.slug
        self.calls=[]
    def hooks(self):
        return dict(boundary=lambda:True,syntax=lambda:self.calls.append("syntax"),reload=lambda:self.calls.append("reload"),verify=lambda:True)
    def apply(self,**kwargs):
        hooks=self.hooks();hooks.update(kwargs)
        return apply(self.site,"b"*64,1,self.pool,self.http,self.folder,**hooks)
    def test_success_exact_pool_and_http_journal(self):
        self.assertTrue(self.apply())
        self.assertEqual(self.pool.read_bytes(),self.new)
        self.assertEqual(read_record(self.http)["files"][self.key],digest(self.new))
        self.assertEqual(read_record(self.folder/"transaction.json")["status"],"done")
        self.assertFalse(pending(self.history))
    def test_syntax_failure_restores_original(self):
        def syntax():
            if self.pool.read_bytes()==self.new:raise RuntimeError("fixture failure")
        with self.assertRaises(RuntimeError):self.apply(syntax=syntax)
        self.assertEqual(self.pool.read_bytes(),self.old)
        self.assertEqual(read_record(self.http),self.record)
        self.assertEqual(read_record(self.folder/"transaction.json")["status"],"rolled_back")
    def test_recover_interrupted_config_without_journal_commit(self):
        self.folder.mkdir(mode=0o700);create(self.folder/"old-pool.conf",self.old,0o600)
        row=row_for(self.site,"b"*64,1,self.record,"preparing")
        journal(self.folder/"transaction.json",row,initial=True);self.pool.write_bytes(self.new)
        self.assertTrue(pending(self.history))
        self.assertTrue(restore(self.site,self.pool,self.http,self.folder,row,**self.hooks()))
        self.assertEqual(self.pool.read_bytes(),self.old)
        self.assertEqual(read_record(self.http),self.record)
        self.assertFalse(pending(self.history))
    def test_unknown_config_never_overwritten(self):
        self.folder.mkdir(mode=0o700);create(self.folder/"old-pool.conf",self.old,0o600)
        row=row_for(self.site,"b"*64,1,self.record,"review");journal(self.folder/"transaction.json",row,initial=True)
        self.pool.write_bytes(b"external change")
        with self.assertRaises(RuntimeError):restore(self.site,self.pool,self.http,self.folder,row,**self.hooks())
        self.assertEqual(self.pool.read_bytes(),b"external change")
        self.assertTrue(pending(self.history))


class ProfileTests(MigrationTests):
    def setUp(self):
        super().setUp()
        # Exact profile migration retains the existing logging variant.
        self.old=self.site.fpm_pool(workers=2,private_logs=True).encode()
        self.new=self.site.fpm_pool(workers=1,private_logs=True).encode()
        self.pool.write_bytes(self.old)
        self.record["files"][self.key]=digest(self.old)
        journal(self.http,self.record)
    def apply(self,**kwargs):
        hooks=self.hooks();hooks.update(kwargs)
        return apply(self.site,"b"*64,2,self.pool,self.http,self.folder,new_workers=1,**hooks)
    def test_recover_interrupted_config_without_journal_commit(self):
        self.folder.mkdir(mode=0o700);create(self.folder/"old-pool.conf",self.old,0o600)
        row=row_for(self.site,"b"*64,2,self.record,"preparing",new_workers=1)
        journal(self.folder/"transaction.json",row,initial=True);self.pool.write_bytes(self.new)
        self.assertTrue(pending(self.history))
        self.assertTrue(restore(self.site,self.pool,self.http,self.folder,row,**self.hooks()))
        self.assertEqual(self.pool.read_bytes(),self.old)
        self.assertEqual(read_record(self.http),self.record)
        self.assertFalse(pending(self.history))
    def test_unknown_config_never_overwritten(self):
        self.folder.mkdir(mode=0o700);create(self.folder/"old-pool.conf",self.old,0o600)
        row=row_for(self.site,"b"*64,2,self.record,"review",new_workers=1)
        journal(self.folder/"transaction.json",row,initial=True)
        self.pool.write_bytes(b"external change")
        with self.assertRaises(RuntimeError):restore(self.site,self.pool,self.http,self.folder,row,**self.hooks())
        self.assertEqual(self.pool.read_bytes(),b"external change")
        self.assertTrue(pending(self.history))
    def test_unlogged_variant_same_log_mode_and_invalid_profile(self):
        record={**self.record,"files":{**self.record["files"],self.key:digest(self.site.fpm_pool(workers=2).encode())}}
        old,new,following=records(self.site,2,record,new_workers=1)
        self.assertEqual(old,self.site.fpm_pool(workers=2).encode())
        self.assertEqual(new,self.site.fpm_pool(workers=1).encode())
        self.assertEqual(following["files"]["etc/nginx/sites-available/vps-site-alpha.conf"],"a"*64)
        for invalid in (True,0,2,3,"1"):
            with self.assertRaises(RuntimeError):records(self.site,2,record,new_workers=invalid)
