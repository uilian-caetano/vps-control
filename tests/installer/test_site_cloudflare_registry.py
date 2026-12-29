from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_cloudflare_registry import entries,save_zone,select_credentials,promote_legacy,summary,verified_zone
from site_hosting_transaction import create

class PolicyTests(unittest.TestCase):
    def test_zone_setup_is_read_only(self):
        config={"zone_id":"a"*32,"zone_name":"example.net","mode":"zone","allowed_domains":[]}
        client=Mock();self.assertEqual(verified_zone(config,"synthetic_token_000000",Mock(return_value=client)).zone_name,"example.net")
        self.assertEqual([c[0] for c in client.method_calls],["verify_zone","records"])

@unittest.skipUnless(os.name=="posix" and os.geteuid()==0,"root Linux descartavel")
class RegistryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.base=Path(temp.name)
        old={"zone_id":"a"*32,"zone_name":"example.net","allowed_domains":["qa.example.net"]}
        create(self.base/"cloudflare.json",json.dumps(old).encode(),0o600)
        create(self.base/"cloudflare.token",b"synthetic_legacy_123456\n",0o600)
        self.client=Mock();self.factory=Mock(return_value=self.client)

    def test_registry_legacy_and_new_zone(self):
        self.assertEqual(select_credentials(["qa.example.net"],self.base)[1],"synthetic_legacy_123456")
        with self.assertRaises(ValueError):select_credentials(["other.example.net"],self.base)
        save_zone("new.example.net","b"*32,"synthetic_new_123456789",base=self.base,client_type=self.factory)
        self.assertEqual(select_credentials(["shop.new.example.net"],self.base)[1],"synthetic_new_123456789")
        data=summary(self.base);self.assertEqual(len(data),2);self.assertTrue(data[0]["legacy"])
        self.assertNotIn("token",json.dumps(data))
        self.assertEqual((self.base/"cloudflare-zones"/("b"*32)/"token").stat().st_mode&0o777,0o600)
        with self.assertRaises(RuntimeError):save_zone("example.net","c"*32,"synthetic_token_123456",base=self.base,client_type=self.factory)

    def test_explicit_promotion_does_not_copy_token(self):
        before=(self.base/"cloudflare.token").stat()
        promote_legacy(base=self.base,client_type=self.factory)
        after=(self.base/"cloudflare.token").stat()
        self.assertEqual((before.st_ino,before.st_mtime_ns),(after.st_ino,after.st_mtime_ns))
        self.assertEqual(select_credentials(["new.example.net"],self.base)[1],"synthetic_legacy_123456")
        self.assertEqual(summary(self.base)[0]["mode"],"zone")
        with self.assertRaises(RuntimeError):promote_legacy(base=self.base,client_type=self.factory)
