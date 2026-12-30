import os,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import site_backup_metadata as m
from site_specs import SiteSpec
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_reserved_continues_to_require_reserved_boundary(self):
        target=SimpleNamespace(fingerprint="a"*64,site=SiteSpec("demo","demo.test",local=True))
        with patch.object(m.os,"geteuid",return_value=0),patch.object(m,"load",return_value=(target,"reserved",set())),patch.object(m,"reserved_boundary",return_value={"fixture":True}) as call:
            self.assertEqual(m.metadata_boundary("demo","a"*64),{"fixture":True});call.assert_called_once_with("demo","a"*64)
    def test_active_metadata_never_demands_idle_uid(self):
        with tempfile.TemporaryDirectory() as d:
            site=SiteSpec("demo","demo.example.net")
            target=SimpleNamespace(fingerprint="a"*64,site=site,runtime="php",id=1,created_at=1)
            with patch.object(m.os,"geteuid",return_value=0),patch.object(m,"load",return_value=(target,"active",set())),patch.object(m,"manifest_path"),patch.object(m,"read_manifest",return_value={"uid":1234}),patch.object(m,"verify"),patch.object(m,"expected_directory",return_value=SimpleNamespace(st_dev=1,st_ino=2)),patch.object(m,"no_nested_mounts"),patch.object(m,"retained",return_value={}):
                value=m.metadata_boundary("demo","a"*64);self.assertEqual(value["state"],"active")
                self.assertEqual(value["site"]["uid"],1234)
                with self.assertRaises(TransactionError):m.metadata_boundary("demo","b"*64)
