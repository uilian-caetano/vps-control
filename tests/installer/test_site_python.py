import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_python import PythonSite, SiteSpec


class PythonApplication(unittest.TestCase):
    def setUp(self):
        self.site = SiteSpec("sample","sample.test",local=True)

    def test_units(self):
        for protocol, server in (("asgi","uvicorn"),("wsgi","gunicorn")):
            app = PythonSite(self.site,protocol,"sample.web:app")
            parts = app.render()
            service = parts[app.name+".service"]
            self.assertIn("User=vps-site-sample",service)
            self.assertIn("/.venv/bin/python3 -I -B -m "+server,service)
            self.assertEqual(app.command()[0], "/srv/vps-control/sites/sample/app/.venv/bin/python3")
            self.assertIn("ExecStart="+" ".join(app.command()),service)
            self.assertIn("ReadWritePaths=/srv/vps-control/sites/sample/data",service)
            self.assertIn("RestrictAddressFamilies=AF_UNIX",service)
            self.assertIn("MemoryMax=192M",service)
            self.assertIn("SocketMode=0660",parts[app.name+".socket"])
            self.assertIn("listen 127.0.0.1:",parts[app.name+".conf"])

    def test_invalid_input(self):
        for entry in ("x:y;id","-flag","a:b\nExecStart=x","../sample:app","x:factory()"):
            with self.assertRaises(ValueError):
                PythonSite(self.site,"asgi",entry)
        for kw in ({"memory":True},{"cpu":0},{"memory":999999}):
            with self.assertRaises(ValueError):
                PythonSite(self.site,"wsgi","a:b",**kw)
