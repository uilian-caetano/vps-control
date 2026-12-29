import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_plan import PublicationTarget,SiteSpec
from site_python_runtime import app_for
from site_python_publication import plan
from site_python_http_transaction import activate,record_for,verify_http


class HttpTransactionTests(unittest.TestCase):
    def setUp(self):
        self.target=PublicationTarget(12,1000,SiteSpec("demosite","example.net"),
                                      ("example.net","www.example.net"),"python-wsgi")
        self.ips={"8.8.8.8"}
        self.answers={name:{"domain":name,"A":{"status":"resolvido","addresses":["8.8.8.8"]},"AAAA":{"status":"sem_registro","addresses":[]}} for name in self.target.names}
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.state=self.base/"state";self.state.mkdir(mode=0o700)
        self.available=self.base/"etc/nginx/sites-available"
        self.enabled=self.base/"etc/nginx/sites-enabled"
        self.available.mkdir(parents=True);self.enabled.mkdir()
        self.path=self.available/"vps-site-demosite.conf"
        self.link=self.enabled/self.path.name
        self.marker=self.state/"demosite.json";self.events=[]
        self.other=self.available/"other.conf";self.other.write_text("preserve")
        self.pool=self.base/"etc/php/8.4/fpm/pool.d";self.pool.mkdir(parents=True)
        (self.pool/"existing.conf").write_text("PHP unchanged")
        self.fail=None
    def record(self):return json.loads(self.marker.read_text())
    def event(self,name):
        self.events.append(name)
        if name==self.fail:raise RuntimeError("synthetic stage failure")
    def run_transaction(self,retry=False):
        return activate(self.target,self.ips,self.answers,set(),base=self.base,state=self.state,
                        preflight=lambda _:self.event("preflight"),syntax=lambda:self.event("syntax"),
                        reload_nginx=lambda:self.event("reload"),probe=lambda _:self.event("probe"),
                        mark_active=lambda _:self.event("commit"),restore_reserved=lambda _:self.event("restore"),
                        probe_previous=lambda:self.event("previous"),retry=retry)
    def test_active_exact_identity_preserves_php_and_other_site(self):
        c=self.run_transaction()
        self.assertEqual(self.record(),record_for(self.target,c,"active"))
        self.assertTrue(verify_http(self.target,c,base=self.base,state=self.state))
        self.assertEqual(self.other.read_text(),"preserve")
        self.assertEqual((self.pool/"existing.conf").read_text(),"PHP unchanged")
        self.assertEqual(self.events,["preflight","syntax","reload","probe","commit"])
        with self.assertRaises(RuntimeError):self.run_transaction()
    def test_probe_failure_rolls_back_permits_explicit_retry(self):
        self.fail="probe"
        with self.assertRaises(RuntimeError):self.run_transaction()
        self.assertEqual(self.record()["status"],"rolled_back")
        self.assertFalse(self.path.exists());self.assertFalse(self.link.is_symlink())
        self.assertEqual(self.events,["preflight","syntax","reload","probe","syntax","reload","previous"])
        self.fail=None
        with self.assertRaises(RuntimeError):self.run_transaction()
        self.run_transaction(retry=True)
        self.assertEqual(self.record()["status"],"active")
    def test_commit_failure_restores_inventory(self):
        self.fail="commit"
        with self.assertRaises(RuntimeError):self.run_transaction()
        self.assertEqual(self.record()["status"],"rolled_back")
        self.assertEqual(self.events[-1],"restore")
    def test_collision_preserved_and_no_journal(self):
        self.path.write_text("not our host")
        with self.assertRaises(RuntimeError):self.run_transaction()
        self.assertEqual(self.path.read_text(),"not our host")
        self.assertFalse(self.marker.exists())
    def test_unknown_config_and_fingerprint_rejected(self):
        c=self.run_transaction()
        self.path.write_text("changed")
        with self.assertRaises(RuntimeError):verify_http(self.target,c,base=self.base,state=self.state)
        self.path.write_text(c["original"])
        modified=PublicationTarget(13,1000,self.target.site,self.target.names,self.target.runtime)
        with self.assertRaises(RuntimeError):verify_http(modified,c,base=self.base,state=self.state)
    def test_inconclusive_rollback_no_retry(self):
        self.fail="syntax"
        with self.assertRaises(RuntimeError):self.run_transaction()
        self.assertEqual(self.record()["status"],"review")
        self.fail=None
        with self.assertRaises(RuntimeError):self.run_transaction(retry=True)
