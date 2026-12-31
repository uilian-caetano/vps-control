import contextlib,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_plan import PublicationTarget,SiteSpec
import activate_python_tls as adapter
from site_python_runtime import app_for
from site_python_publication import plan
from site_python_starter import probe_identity

class PythonTlsTests(unittest.TestCase):
    def setUp(self):
        self.target=PublicationTarget(20,100,SiteSpec("pythonapp","site.example.net"),
                                      ("alias.example.net","site.example.net"),"python-asgi")
        self.ips={"8.8.8.8"};self.answers={n:{"domain":n,"A":{"status":"resolvido","addresses":["8.8.8.8"]},"AAAA":{"status":"sem_registro","addresses":[]}} for n in self.target.names}
        self.candidate=plan(app_for(self.target),list(self.target.names),self.ips,self.answers,set())
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.challenge=self.root/".well-known/acme-challenge"
        self.challenge.mkdir(parents=True)
    def test_plan_has_root_challenge_on_tls_and_redirect_listener(self):
        self.assertEqual(self.candidate["https"].count("location ^~ /.well-known/acme-challenge/"),4)
        self.assertEqual(self.candidate["challenge_http"].count("location ^~ /.well-known/acme-challenge/"),2)
        self.assertNotIn("fastcgi_pass",self.candidate["https"])
    def fake_probe(self,initial,fail=False):
        candidate={**self.candidate,"webroot":str(self.root)}
        called=[]
        def probe(c,path,body,fp):
            self.assertEqual(c,candidate);self.assertEqual(fp,b"certificate")
            if path.startswith("/.well-known/"):
                self.assertEqual((self.challenge/Path(path).name).read_bytes(),body)
            called.append((path,body))
            if fail:raise RuntimeError("probe failed")
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(adapter.tls,"verify_certificate",return_value=b"certificate"))
            stack.enter_context(patch.object(adapter.tls,"prepare_challenge"))
            http=stack.enter_context(patch.object(adapter.tls,"probe_http"))
            redirect=stack.enter_context(patch.object(adapter,"probe_redirect"))
            stack.enter_context(patch.object(adapter,"probe_https_path",side_effect=probe))
            if fail:
                with self.assertRaises(RuntimeError):adapter.probe_https(candidate,self.target,initial=initial)
                http.assert_not_called();redirect.assert_not_called()
            else:
                adapter.probe_https(candidate,self.target,initial=initial)
                http.assert_called_once_with(candidate);redirect.assert_called_once_with(candidate)
        self.assertFalse(list(self.challenge.iterdir()))
        return called
    def test_initial_proves_root_nonce_and_starter(self):
        calls=self.fake_probe(True)
        name,marker=probe_identity(self.target.fingerprint)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[1],("/"+name,marker.encode()))
    def test_renewal_independent_of_app_code(self):
        self.assertEqual(len(self.fake_probe(False)),1)
    def test_failed_tls_probe_removes_only_nonce(self):
        self.fake_probe(True,fail=True)
    @patch("activate_python_tls.check_link")
    @patch("activate_python_tls.verify_runtime")
    @patch("activate_python_tls.read_record")
    def test_reject_legacy_php_or_wrong_fingerprint(self,read,verify,link):
        from site_python_http_transaction import record_for
        expected=record_for(self.target,self.candidate,"active")
        read.return_value={**expected,"fingerprint":"f"*64}
        with self.assertRaises(RuntimeError):adapter.verify_identity(self.target,self.candidate)
        verify.assert_not_called();link.assert_not_called()
        read.return_value=expected
        adapter.verify_identity(self.target,self.candidate)
        verify.assert_called_once_with(self.target)

    @patch("provision_site_account.verify")
    @patch("provision_site_account.read_manifest")
    @patch("activate_python_tls.check_file")
    @patch("activate_python_tls.directory")
    @patch("activate_python_tls.check_link")
    @patch("activate_python_tls.verify_runtime")
    @patch("activate_python_tls.read_record")
    def test_renewal_proves_units_without_running_app(self,read,live,link,directory,check_file,manifest,account):
        from site_python_http_transaction import record_for
        from site_python_runtime import record_for as runtime_record
        read.side_effect=[record_for(self.target,self.candidate,"active"),runtime_record(self.target,"active")]
        adapter.verify_identity(self.target,self.candidate,live=False)
        live.assert_not_called();self.assertEqual(check_file.call_count,2)
        account.assert_called_once()
