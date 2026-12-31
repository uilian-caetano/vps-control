import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_plan import PublicationTarget,SiteSpec
from site_python_runtime import app_for,record_for,preparation_record
from site_publication_inventory import runtime_facts,python_hosting_facts
from site_python_http_transaction import record_for as http_record
from site_python_publication import plan

class PythonInventoryTests(unittest.TestCase):
    def setUp(self):
        self.target=PublicationTarget(1,2,SiteSpec("sample","site.example.net"),("alias.example.net","site.example.net"),"python-wsgi")
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.runtime=self.base/"runtime";self.runtime.mkdir(mode=0o700)
        self.prep=self.base/"prep";self.prep.mkdir(mode=0o700)
    def write(self,path,value):
        path.write_text(json.dumps(value));path.chmod(0o600)
    @patch("site_python_runtime.clean_boundary")
    @patch("site_python_runtime.app_paths")
    def test_new_runtime_refuses_unknown_preparation(self,paths,empty):
        app_root=self.base/"app";env=self.base/"site.env"
        paths.return_value=(app_root,None,None,None,env)
        self.assertFalse(runtime_facts(self.target,"reserved",registry=self.runtime,preparation=self.prep))
        env.touch()
        with self.assertRaises(RuntimeError):runtime_facts(self.target,"reserved",registry=self.runtime,preparation=self.prep)
        env.unlink()
        self.write(self.prep/"sample.json",preparation_record(self.target,"review"))
        with self.assertRaises(RuntimeError):runtime_facts(self.target,"reserved",registry=self.runtime,preparation=self.prep)
    @patch("provision_site_account.read_manifest",return_value={"uid":123})
    @patch("provision_site_account.verify")
    @patch("site_python_runtime.verify_app")
    @patch("site_python_runtime.clean_boundary")
    @patch("site_python_runtime.verify_live",return_value=192)
    def test_exact_active_and_rolled_back_runtime(self,live,empty,app,account,manifest):
        self.write(self.prep/"sample.json",preparation_record(self.target,"prepared"))
        self.write(self.runtime/"sample.json",record_for(self.target,"active"))
        self.assertTrue(runtime_facts(self.target,"reserved",registry=self.runtime,preparation=self.prep))
        self.write(self.runtime/"sample.json",record_for(self.target,"rolled_back"))
        self.assertFalse(runtime_facts(self.target,"reserved",registry=self.runtime,preparation=self.prep))
        with self.assertRaises(RuntimeError):runtime_facts(self.target,"active",registry=self.runtime,preparation=self.prep)
    @patch("activate_hosting_tls.contact",return_value=None)
    def test_exact_http_and_no_php_pool(self,contact):
        ips={"8.8.8.8"};answers={n:{"domain":n,"A":{"status":"resolvido","addresses":["8.8.8.8"]},"AAAA":{"status":"sem_registro","addresses":[]}} for n in self.target.names}
        candidate=plan(app_for(self.target),list(self.target.names),ips,answers,set())
        data=http_record(self.target,candidate,"active")
        config=self.base/candidate["nginx_file"];config.parent.mkdir(parents=True)
        config.write_text(candidate["original"]);config.chmod(0o644)
        link=self.base/data["enabled"];link.parent.mkdir(parents=True);link.symlink_to(config)
        self.write(self.runtime/"sample.json",data)
        self.assertEqual(python_hosting_facts(self.target,"active",set(),ips,answers,base=self.base,journal_dir=self.runtime),(True,True,False))
        self.write(self.runtime/"sample.json",{**data,"runtime":"php"})
        with self.assertRaises(RuntimeError):python_hosting_facts(self.target,"active",set(),ips,answers,base=self.base,journal_dir=self.runtime)
