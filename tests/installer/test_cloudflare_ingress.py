import base64
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from cloudflare_ingress import decode_ciphertext


class IngressTests(unittest.TestCase):
    def test_ciphertext_only(self):
        envelope=base64.b64encode(b"x"*384).decode("ascii")
        self.assertEqual(decode_ciphertext(envelope),b"x"*384)
        for value in ("synthetic_token_1234567890",None,"A"*511,"!"*512,"A"*513):
            with self.assertRaises(ValueError):decode_ciphertext(value)


if __name__=="__main__":
    unittest.main()
