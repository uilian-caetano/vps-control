import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_plan import PublicationTarget,SiteSpec
from site_python_runtime import app_for,record_for,preparation_record
import site_python_removal as removal
from site_python_publication import plan
from site_python_http_transaction import record_for as http_record
from site_removal_public import expected_dns,deactivate

class RuntimeBackend:
    def __init__(self,fail=False):self.calls=[];self.fail=fail
    def stop(self,app,definitions,written,unit_dir):
        self.calls.append("stop")
        if self.fail:raise RuntimeError("synthetic stop failure")
        assert all(path.exists() for path in written)
        return True
    def after_remove(self,target,unit_dir):
        self.calls.append("empty")
        assert not list(unit_dir.iterdir())
        return True

class PythonRemovalTests(unittest.TestCase):
    def setUp(self):
        self.target=PublicationTarget(1,2,SiteSpec("sample","site.example.net"),
                                      ("alias.example.net","site.example.net"),"python-wsgi")
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.runtime=self.base/"runtime";self.runtime.mkdir(mode=0o700)
        self.prep=self.base/"prep";self.prep.mkdir(mode=0o700)
        self.units=self.base/"units";self.units.mkdir(mode=0o700)
        self.legacy=self.base/"legacy";self.legacy.mkdir(mode=0o700)
        self.app=self.base/"app";self.env=self.base/"env";self.app.mkdir()
        (self.app/"main.py").write_text("user code")
        self.env.write_text("VPS_SITE_DATA=synthetic\n");self.env.chmod(0o600)
        self.write(self.prep/"sample.json",preparation_record(self.target,"prepared"))
        self.value=record_for(self.target,"active")
        self.write(self.runtime/"sample.json",self.value)
        for name,body in self.value["units"].items():
            path=self.units/name;path.write_text(body);path.chmod(0o644)
    def write(self,path,value):path.write_text(json.dumps(value));path.chmod(0o600)
    def boundary(self):
        with patch.object(removal,"app_paths",return_value=(self.app,None,None,None,self.env)), \
             patch.object(removal,"verify_app"),patch.object(removal,"verify_units"):
            return removal.runtime_plan(self.target,"active",{"uid":123},registry=self.runtime,
                                        preparation=self.prep,unit_dir=self.units,legacy=self.legacy)
    def test_verified_runtime_archives_files_and_preserves_user_code(self):
        candidate=self.boundary();backup=self.base/"archive";backend=RuntimeBackend()
        self.assertEqual(removal.retire_runtime(candidate,backup,backend=backend),"disabled")
        self.assertEqual(backend.calls,["stop","empty"])
        self.assertFalse(self.env.exists());self.assertFalse(list(self.units.iterdir()))
        self.assertFalse(list(self.runtime.iterdir()));self.assertFalse(list(self.prep.iterdir()))
        self.assertEqual((self.app/"main.py").read_text(),"user code")
        self.assertEqual(json.loads((backup/"retirement.json").read_text())["status"],"disabled")
        self.assertEqual((backup/"environment").stat().st_mode&0o777,0o600)
    def test_refuse_altered_runtime_or_unknown_legacy(self):
        path=self.units/next(iter(self.value["units"]));path.write_text("foreign")
        with self.assertRaises(RuntimeError):self.boundary()
        path.write_text(self.value["units"][path.name]);self.write(self.legacy/"sample.json",{})
        with self.assertRaises(RuntimeError):self.boundary()
    def test_stop_failure_keeps_sources_and_review(self):
        candidate=self.boundary();backup=self.base/"archive"
        with self.assertRaises(RuntimeError):removal.retire_runtime(candidate,backup,backend=RuntimeBackend(True))
        self.assertTrue(self.env.exists());self.assertEqual(len(list(self.units.iterdir())),2)
        self.assertEqual(json.loads((backup/"retirement.json").read_text())["status"],"review")
    def test_inode_change_is_not_removed(self):
        candidate=self.boundary();self.env.unlink();self.env.write_text("changed");self.env.chmod(0o600)
        with self.assertRaises(RuntimeError):removal.retire_runtime(candidate,self.base/"archive",backend=RuntimeBackend())
        self.assertEqual(self.env.read_text(),"changed")
    def test_one_nginx_config_only_and_no_php_reload(self):
        ips={"8.8.8.8"};candidate=plan(app_for(self.target),list(self.target.names),ips,expected_dns(self.target,ips),set())
        record=http_record(self.target,candidate,"active")
        config=self.base/candidate["nginx_file"];config.parent.mkdir(parents=True)
        link=self.base/record["enabled"];link.parent.mkdir(parents=True)
        config.write_text(candidate["original"]);config.chmod(0o644);link.symlink_to(config)
        self.write(self.runtime/"sample.json",record)
        pool=self.base/"etc/php/8.4/fpm/pool.d";pool.mkdir(parents=True)
        other=pool/"other.conf";other.write_text("PHP stays")
        boundary=removal.public_resources(self.target,ips,set(),base=self.base,state=self.runtime)
        self.assertEqual(set(boundary["files"]),{config})
        calls=[]
        self.assertEqual(deactivate(boundary,self.base/"nginx-backup",syntax=lambda:calls.append("syntax"),
                                   reload_services=lambda:calls.append("nginx"),require_idle=lambda:None),"disabled")
        self.assertEqual(calls,["syntax","nginx"]);self.assertFalse(config.exists());self.assertFalse(link.is_symlink())
        self.assertEqual(other.read_text(),"PHP stays")
