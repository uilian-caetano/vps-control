import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_active_maintenance import render,Maintenance,prove_current
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_listener_preservation_and_no_application_execution(self):
        body=render("demo",["a.example.net","b.example.net"],{"8.8.8.8","2001:4860:4860::8888"},True)
        for listen in (b"listen 80;",b"listen [::]:80;",b"listen 443 ssl;",b"listen [::]:443 ssl;"):
            self.assertEqual(body.count(listen),2)
        self.assertEqual(body.count(b"return 503"),4)
        self.assertNotIn(b"fastcgi_pass",body);self.assertNotIn(b"root ",body)
    def test_pause_resume_and_unknown_refusal(self):
        for unknown in (False,True):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);a=root/"nginx";b=root/"fpm";link=root/"enabled"
                a.write_bytes(b"canonical nginx");b.write_bytes(b"canonical PHP");a.chmod(0o644);b.chmod(0o644);link.symlink_to(a)
                plan={"slug":"demo","files":{a:a.read_bytes(),b:b.read_bytes()},"link":link,"nginx":a,"tls":None}
                content=render("demo",["demo.example.net"],{"8.8.8.8"},False)
                def active():return a.read_bytes()==plan["files"][a] and b.exists() and b.read_bytes()==plan["files"][b]
                obj=Maintenance(plan,content,root/"private",boundary=lambda:True,syntax=lambda:None,
                                reload_services=lambda:None,wait_idle=lambda:True,prove_active=active)
                self.assertTrue(obj.pause());self.assertTrue(prove_current(plan,content,root/"private",paused=True))
                self.assertEqual(a.read_bytes(),content);self.assertFalse(b.exists());self.assertTrue(link.is_symlink())
                if unknown:
                    a.write_bytes(b"unknown")
                    with self.assertRaises(TransactionError):obj.resume()
                    self.assertEqual(a.read_bytes(),b"unknown")
                else:self.assertTrue(obj.resume());self.assertTrue(active())

class ProbeTests(unittest.TestCase):
    def test_http_maintenance_probe_keeps_plan_parameter(self):
        from unittest.mock import patch,MagicMock
        from site_backup_active_runtime import maintenance_health
        raw=MagicMock();raw.__enter__.return_value=raw
        reply=MagicMock();reply.status=503;reply.getheader.side_effect=lambda name:{"Retry-After":"60","X-CDNS-Maintenance":"demo"}.get(name)
        value={"slug":"demo","addresses":["8.8.8.8"],"domains":["demo.example.net"],"tls":None}
        with patch("socket.create_connection",return_value=raw),patch("http.client.HTTPResponse",return_value=reply):
            self.assertTrue(maintenance_health(value))
            raw.sendall.assert_called_once()

    def test_reload_converges_before_capture(self):
        from unittest.mock import patch,MagicMock
        from site_backup_active_runtime import maintenance_health
        raw=MagicMock();raw.__enter__.return_value=raw
        old=MagicMock();old.status=200;old.getheader.return_value=None
        new=MagicMock();new.status=503;new.getheader.side_effect=lambda name:{"Retry-After":"60","X-CDNS-Maintenance":"demo"}.get(name)
        value={"slug":"demo","addresses":["8.8.8.8"],"domains":["demo.example.net"],"tls":None}
        with patch("socket.create_connection",return_value=raw),patch("http.client.HTTPResponse",side_effect=[old,new]),patch("time.sleep"):
            self.assertTrue(maintenance_health(value));self.assertEqual(raw.sendall.call_count,2)
