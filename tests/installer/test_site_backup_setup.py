import os,sys,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import site_backup_setup as s
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def case(self,folder):
        base=Path(folder);base.chmod(0o700)
        store=base/"site-backups"
        return dict(BASE=base,STORE=store,HISTORY=store/"jobs",ARCHIVES=store/"archives",
                    KEYS=base/"keys",SETUP=base/"setup",RETIRED=base/"retired",LEGACY=(base/"legacy",))
    def test_initialize_proof_and_partial_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            roots=self.case(d);source={"site":{"slug":"backup"},"source_device":1}
            with patch.multiple(s,**roots),patch.object(s,"compatible_pair",return_value={"a":1}),patch.object(s,"reserved_boundary",return_value=source),patch.object(s,"account_absent",return_value=True),patch.object(s,"service_proof",return_value={"service":"active"}),patch.object(s,"exact_folder"):
                v=s.material("backup","a"*64,{"a":1},"initialize")
                self.assertEqual(v["operation"],"initialize");self.assertIsNone(v["confinement"])
                roots["STORE"].mkdir()
                with self.assertRaises(TransactionError):s.material("backup","a"*64,{"a":1},"initialize")
    def test_no_adoption_of_legacy_store(self):
        with tempfile.TemporaryDirectory() as d:
            roots=self.case(d);roots["LEGACY"][0].mkdir()
            with patch.multiple(s,**roots),patch.object(s,"compatible_pair",return_value={"a":1}),patch.object(s,"exact_folder"),patch.object(s,"reserved_boundary") as boundary:
                with self.assertRaises(TransactionError):s.material("backup","a"*64,{"a":1},"initialize")
                boundary.assert_not_called()
    def test_key_plan_requires_dedicated_context(self):
        with tempfile.TemporaryDirectory() as d:
            roots=self.case(d);source={"site":{"slug":"backup"}}
            with patch.multiple(s,**roots),patch.object(s,"compatible_pair",return_value={"a":1}),patch.object(s,"reserved_boundary",return_value=source),patch.object(s,"existing",return_value=True),patch.object(s,"service_proof",return_value={"service":"active"}),patch.object(s,"exact_folder"),patch.object(s,"generation",return_value="a"*64),patch.object(s,"dedicated_context",side_effect=TransactionError("dedicated required")):
                with self.assertRaises(TransactionError):s.material("backup","a"*64,{"a":1},"key")
if __name__=="__main__":unittest.main()
