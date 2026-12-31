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

class SyntaxTests(unittest.TestCase):
    def test_exact_private_syntax_child_and_unchanged_worker_caps(self):
        from unittest.mock import patch
        from subprocess import CompletedProcess
        from site_backup_active_maintenance import syntax,SYNTAX_UNIT,SYNTAX_PROPERTIES,SYNTAX_ENTRY
        from site_backup_active_unit import PROPERTIES
        ok=CompletedProcess([],0,"","nginx: the configuration file syntax is ok\nnginx: configuration file test is successful\n")
        with patch("site_backup_active_maintenance.run",side_effect=[None,ok]) as cmd:
            syntax()
            self.assertEqual(cmd.call_args_list[0].args,("/usr/sbin/php-fpm8.4","-t"))
            self.assertEqual(cmd.call_args.args[-5:-1],("/usr/bin/python3","-I","-B",SYNTAX_ENTRY))
            self.assertTrue(cmd.call_args.args[-1].isdigit())
            self.assertIn("--unit="+SYNTAX_UNIT,cmd.call_args.args)
            self.assertIn("--property=PrivateNetwork=yes",cmd.call_args.args)
            self.assertIn("--property=ProtectSystem=strict",cmd.call_args.args)
            self.assertIn("--property=IPAddressDeny=any",cmd.call_args.args)
            self.assertFalse(any("ReadWritePaths" in v for v in SYNTAX_PROPERTIES))
            self.assertFalse(any("CAP_NET_BIND_SERVICE" in v for v in PROPERTIES))
        for msg in ("", "syntax is ok\nconflicting server name\ntest is successful"):
            with patch("site_backup_active_maintenance.run",side_effect=[None,CompletedProcess([],0,msg,"")]):
                with self.assertRaises(TransactionError):syntax()

    def test_private_network_capabilities_and_tmpfs_required(self):
        from site_backup_active_maintenance import syntax_scope
        state="NoNewPrivs: 1\nCapEff: 00000402\nCapPrm: 00000402\nCapBnd: 00000402\nCapInh: 0\nCapAmb: 0"
        mounts="1 0 0:1 / / ro - overlay overlay ro\n2 1 0:2 / /run rw,nosuid,nodev,noexec - tmpfs tmpfs rw\n3 1 0:3 / /var/log/nginx rw,nosuid,nodev,noexec - tmpfs tmpfs rw"
        self.assertTrue(syntax_scope(1,2,{"lo"},state,mounts))
        for args in ((1,1,{"lo"},state,mounts),(1,2,{"lo","eth0"},state,mounts),
                     (1,2,{"lo"},state.replace("00000402","00000403"),mounts),
                     (1,2,{"lo"},state,mounts.replace("tmpfs tmpfs","ext4 disk")),
                     (1,2,{"lo"},state,mounts.replace("/ / ro","/ / rw"))):
            with self.assertRaises(TransactionError):syntax_scope(*args)
