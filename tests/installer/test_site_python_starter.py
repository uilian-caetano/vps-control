import asyncio
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_python_starter import BASE,probe_identity,starter
from site_publication_plan import PublicationTarget,SiteSpec
from unittest.mock import patch
from activate_python_http import probe_public

class StarterTests(unittest.TestCase):
    def callable(self,protocol,fingerprint):
        namespace={}
        exec(compile(starter(protocol,fingerprint),"<generated-starter>","exec"),namespace)
        return namespace["app"]
    def test_wsgi_only_exact_route_has_site_marker(self):
        fingerprint="a"*64;name,marker=probe_identity(fingerprint)
        app=self.callable("wsgi",fingerprint)
        for path,want in (("/",BASE["wsgi"]),("/"+name,marker.encode()),("/other",BASE["wsgi"])):
            status=[]
            self.assertEqual(app({"PATH_INFO":path},lambda value,headers:status.append(value)),[want])
            self.assertEqual(status,["200 OK"])
        other=self.callable("wsgi","b"*64)
        self.assertNotEqual(other({"PATH_INFO":"/"+name},lambda *_:None),[marker.encode()])
    def test_asgi_only_exact_route_has_site_marker(self):
        fingerprint="c"*64;name,marker=probe_identity(fingerprint)
        app=self.callable("asgi",fingerprint)
        async def request(path):
            values=[]
            async def send(value):values.append(value)
            await app({"type":"http","path":path},None,send)
            return values
        self.assertEqual(asyncio.run(request("/"))[-1]["body"],BASE["asgi"])
        self.assertEqual(asyncio.run(request("/"+name))[-1]["body"],marker.encode())
    def test_invalid_fingerprint_and_protocol(self):
        for value in ("a"*63,"A"*64,"evil\n",None):
            with self.assertRaises(ValueError):probe_identity(value)
        with self.assertRaises(ValueError):starter("php","a"*64)
    @patch("activate_python_http.hosting.services")
    @patch("activate_python_http.verify_runtime")
    @patch("activate_python_http.wait_http_probe")
    @patch("activate_python_http.probe_socket")
    def test_all_aliases_and_families_share_verified_runtime(self,socket_probe,host_probe,verify,services):
        target=PublicationTarget(1,100,SiteSpec("demo","example.net"),
                                 ("example.net","www.example.net"),"python-asgi")
        candidate={"addresses":["8.8.8.8","2001:4860:4860::8888"]}
        probe_public(target,candidate)
        socket_probe.assert_called_once()
        self.assertEqual({(c.args[0],c.args[1]) for c in host_probe.call_args_list},
                         {(host,name) for host in ("127.0.0.1","::1") for name in target.names})
        self.assertTrue(all(c.args[2:4]==probe_identity(target.fingerprint) for c in host_probe.call_args_list))
        verify.assert_called_once_with(target);services.assert_called_once()
