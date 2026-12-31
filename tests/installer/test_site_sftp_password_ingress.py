import base64,json,shutil,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import site_sftp_password_ingress as ingress

class PasswordIngressTests(unittest.TestCase):
    def setUp(self):
        self.hash="$2y$12$"+"A"*53
        self.request={"purpose":ingress.PURPOSE,"slug":"sample","fingerprint":"a"*64,"hash":self.hash}
    def raw(self,**values):return json.dumps(self.request|values,separators=(",",":")).encode("ascii")
    def test_context_binding_and_payload_limits(self):
        self.assertEqual(ingress.payload(self.raw(),"sample","a"*64),self.hash)
        for value in (self.raw(slug="other"),self.raw(fingerprint="b"*64),self.raw(purpose="cloudflare"),self.raw(hash="plaintext"),self.raw(extra="secret"),b'{"purpose":"x","purpose":"y"}',b"A"*343):
            with self.assertRaises((ValueError,RuntimeError)):ingress.payload(value,"sample","a"*64)
    @unittest.skipUnless(shutil.which("openssl"),"OpenSSL unavailable")
    def test_real_oaep_decrypt_binds_identity(self):
        with tempfile.TemporaryDirectory() as root:
            private=Path(root)/"private.pem";public=Path(root)/"public.pem"
            private.write_bytes(ingress.openssl("genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:3072"))
            public.write_bytes(ingress.openssl("pkey","-pubout",input_data=private.read_bytes()))
            body=ingress.openssl("pkeyutl","-encrypt","-pubin","-inkey",str(public),"-pkeyopt","rsa_padding_mode:oaep",input_data=self.raw())
            cipher=base64.b64encode(body).decode()
            self.assertEqual(len(cipher),512);self.assertNotIn(self.hash,cipher)
            with patch.object(ingress,"PRIVATE",private),patch.object(ingress,"read_key"),patch.object(ingress.os,"geteuid",return_value=0):
                self.assertEqual(ingress.decrypt(cipher,"sample","a"*64),self.hash)
                with self.assertRaises(RuntimeError):ingress.decrypt(cipher,"sample","b"*64)
