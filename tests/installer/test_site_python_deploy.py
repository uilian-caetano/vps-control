import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import deploy_python as deploy


class Deploy(unittest.TestCase):
    def test_probe(self):
        app=deploy.PythonSite(deploy.SiteSpec("sample","sample.test",local=True),"wsgi","main:app")
        self.assertEqual(app.name,"vps-python-sample")
        with patch("socket.AF_UNIX", 1, create=True), patch("socket.socket") as socket:
            stream=socket.return_value.__enter__.return_value.makefile.return_value.__enter__.return_value
            stream.readline.return_value=b"HTTP/1.1 200 OK\r\n"
            deploy.probe(app)
            stream.readline.return_value=b"HTTP/1.1 500 Error\r\n"
            with self.assertRaises(RuntimeError):
                deploy.probe(app)

    @unittest.skipUnless(os.name=="posix","permissões POSIX")
    def test_regular(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"file"
            path.write_text("data")
            path.chmod(0o600)
            self.assertEqual(len(deploy.regular(path,os.geteuid())),64)
            link=Path(tmp)/"link"
            link.symlink_to(path)
            with self.assertRaises(RuntimeError):
                deploy.regular(link,os.geteuid())
            path.chmod(0o666)
            with self.assertRaises(RuntimeError):
                deploy.regular(path,os.geteuid())
