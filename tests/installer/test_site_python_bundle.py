import io,sys,stat,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_python_bundle import read_bundle,wrapper,MAX_FILE
from site_python_starter import probe_identity

def archive(entries):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,body in entries:z.writestr(name,body)
    return buffer.getvalue()

class PythonBundleTests(unittest.TestCase):
    def test_stable_manifest_and_no_execution(self):
        entries=[('application.py',b'raise RuntimeError("not executed")'),('templates/index.html',b'<h1>QA</h1>')]
        a=read_bundle(archive(entries));b=read_bundle(archive(list(reversed(entries))))
        self.assertEqual(a,b);self.assertEqual(dict(a.files)['__init__.py'],b'')
        self.assertEqual(a,read_bundle(archive(entries+[('templates/',b'')])))
        self.assertEqual(len(a.digest),64)
    def test_bad_paths_rejected(self):
        for name in ('../a.py','/a.py','C:/a.py','a\\b.py','.env','a/.env','requirements.txt','x/__pycache__/x.py','a.py.','a.bin','a\x00.py','__init__.py'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                read_bundle(archive([('application.py',b'app=1'),(name,b'x')]))
        for extras in [[('APPLICATION.PY',b'x')],[('a.py',b'x'),('a.py/b.py',b'x')],[('A/x.py',b'x'),('a/y.py',b'x')]]:
            with self.assertRaises(ValueError):read_bundle(archive([('application.py',b'app=1'),*extras]))
    def test_symlink_and_size_rejected(self):
        info=zipfile.ZipInfo('link.py');info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
        with self.assertRaises(ValueError):read_bundle(archive([('application.py',b'app=1'),(info,b'/etc/passwd')]))
        with self.assertRaises(ValueError):read_bundle(archive([('application.py',b'x'*(MAX_FILE+1))]))
        with self.assertRaises(ValueError):read_bundle(archive([('readme.txt',b'x')]))
    def test_wrapper_is_fixed_and_compiles(self):
        for proto in ('wsgi','asgi'):
            src=wrapper(proto,'a'*64)
            compile(src,'main.py','exec')
            name,marker=probe_identity('a'*64)
            self.assertIn(name.encode(),src);self.assertIn(marker.encode(),src)
            self.assertIn(b'from uploaded_app.application import app',src)
        with self.assertRaises(ValueError):wrapper('bad','a'*64)
