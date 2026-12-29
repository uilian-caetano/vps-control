from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_cloudflare_zone_policy import ZonePolicy,select_zone

class ZoneTests(unittest.TestCase):
    def setUp(self):
        self.old={"zone_id":"a"*32,"zone_name":"example.net","allowed_domains":["qa.example.net"]}
        self.new={**self.old,"mode":"zone","allowed_domains":[]}

    def test_legacy_exact_scope(self):
        self.assertTrue(ZonePolicy.parse(self.old).permits("qa.example.net"))
        with self.assertRaises(ValueError):select_zone([self.old],["new.example.net"])

    def test_explicit_zone_scope(self):
        for name in ("example.net","new.example.net","loja.new.example.net"):
            self.assertEqual(select_zone([self.new],[name]).zone_id,"a"*32)
        for name in ("notexample.net","example.net.evil.net"):
            with self.assertRaises(ValueError):select_zone([self.new],[name])

    def test_specific_zone_refusal_no_parent_fallback(self):
        child={"zone_id":"b"*32,"zone_name":"dev.example.net","allowed_domains":["qa.dev.example.net"]}
        self.assertEqual(select_zone([self.new,child],["qa.dev.example.net"]).zone_id,"b"*32)
        with self.assertRaises(ValueError):select_zone([self.new,child],["other.dev.example.net"])
        with self.assertRaises(ValueError):select_zone([self.new,child],["qa.dev.example.net","www.example.net"])

    def test_bad_configs(self):
        for value in ({**self.old,"mode":"all"},{**self.old,"zone_id":"notid"},{**self.old,"allowed_domains":[]},
                      {**self.new,"allowed_domains":["outside.net"]}):
            with self.assertRaises(ValueError):ZonePolicy.parse(value)
        with self.assertRaises(ValueError):select_zone([self.old,self.new],["qa.example.net"])
