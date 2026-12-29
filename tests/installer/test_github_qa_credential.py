import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import github_qa_credential as c

class Access:
    def __init__(self,token):self.token=token
    def verify_access(self):return True

class CredentialTests(unittest.TestCase):
    @unittest.skipUnless(os.name=="posix" and os.geteuid()==0,"root fixture")
    def test_save_verify_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);secret=base/"token";fake="github_pat_"+"A"*50
            with patch.multiple(c,BASE=base,SECRET=secret),patch.object(c,"token_from_envelope",return_value=fake):
                with self.assertRaises(RuntimeError):c.save("opaque",client_type=Access)
                c.save("opaque",confirm=True,client_type=Access)
                self.assertEqual(secret.stat().st_mode&0o777,0o600);self.assertEqual(c.read_token(),fake)
                with self.assertRaises(RuntimeError):c.save("opaque",confirm=True,client_type=Access)
                secret.chmod(0o644)
                with self.assertRaises(RuntimeError):c.read_token()
