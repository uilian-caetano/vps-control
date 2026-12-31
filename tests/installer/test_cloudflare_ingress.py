import base64
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from cloudflare_ingress import decode_ciphertext
import cloudflare_ingress as ingress


class IngressTests(unittest.TestCase):
    @unittest.skipUnless(os.name=="posix" and getattr(os,"geteuid",lambda:1)()==0 and shutil.which("php") and shutil.which("openssl"),
                         "requer root Debian, PHP e OpenSSL")
    def test_php_openssl_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);private=base/"secret.pem";public=base/"public.pem"
            with patch.multiple(ingress,BASE=base,PRIVATE=private,PUBLIC=public):
                ingress.initialize();ingress.initialize()
                code="$secret=stream_get_contents(STDIN); if(!openssl_public_encrypt($secret,$out,file_get_contents($argv[1]),OPENSSL_PKCS1_OAEP_PADDING)) exit(1); echo base64_encode($out);"
                ciphertext=subprocess.check_output(["php","-r",code,str(public)],input=b"synthetic_token_000000").decode("ascii")
                self.assertEqual(ingress.decrypt(ciphertext),"synthetic_token_000000")
                self.assertEqual(private.stat().st_mode&0o777,0o600)
                self.assertEqual(public.stat().st_mode&0o777,0o644)

    def test_ciphertext_only(self):
        envelope=base64.b64encode(b"x"*384).decode("ascii")
        self.assertEqual(decode_ciphertext(envelope),b"x"*384)
        for value in ("synthetic_token_1234567890",None,"A"*511,"!"*512,"A"*513):
            with self.assertRaises(ValueError):decode_ciphertext(value)


if __name__=="__main__":
    unittest.main()
