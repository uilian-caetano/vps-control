import hashlib,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_python_inline_deploy import archive,deploy,LIMIT
from site_python_bundle import read_bundle

class InlineDeployTests(unittest.TestCase):
    def test_exact_source_and_no_execution(self):
        source=b'raise RuntimeError("not executed")'
        sha=hashlib.sha256(source).hexdigest();raw=archive(source,sha)
        self.assertEqual(raw,archive(source,sha))
        self.assertEqual(dict(read_bundle(raw).files)['application.py'],source)
        for bad in (b'',b'x'*(LIMIT+1),b'a\0b',b'\xff'):
            with self.assertRaises(ValueError):archive(bad,hashlib.sha256(bad).hexdigest())
        with self.assertRaises(ValueError):archive(source,'a'*64)
    def test_no_root_action_without_confirmations(self):
        with self.assertRaises(RuntimeError):deploy('sample','a'*64,'4a1be4bf-8a33-4511-82fa-e9b6ce567193',b'x','a'*64)
