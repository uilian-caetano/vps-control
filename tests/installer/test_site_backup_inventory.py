import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import json,os,tempfile,unittest
from pathlib import Path
from site_backup_inventory import inventory,inspected
from site_backup_manifest import site_identity
from site_specs import SiteSpec
from site_backup_transaction import plan,MAX_BACKUP_HISTORY
from unittest.mock import patch
import site_backup_maintenance as maintenance
from site_hosting_transaction import TransactionError
class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.history=self.root/"jobs";self.archives=self.root/"archives"
        for p in (self.history,self.archives):p.mkdir(mode=0o700)
        self.a=site_identity(SiteSpec("alpha","alpha.example.net"),1,1796083200,1001,runtime="php")
        self.b=site_identity(SiteSpec("bravo","bravo.example.net"),2,1796083200,1002,runtime="php")
    def add(self,identity,n):
        job=f"{n:032x}";archive=f"{n:064x}"
        folder=self.history/job;folder.mkdir(mode=0o700)
        material=plan({"site":identity,"release":"a"*64,"services":"b"*64,"source":"c"*64,
                       "key_id":"d"*64,"destination":"e"*64,"admitted_bytes":1024,"dedicated_cipher_uid":1003})
        record={"version":1,"job":job,"phase":"done","plan":material,
                "artifact":{"site":identity,"archive_id":archive,"cipher_sha256":"a"*64,"manifest_sha256":"b"*64,"files":1,"bytes":4}}
        path=folder/"transaction.json";path.write_text(json.dumps(record));path.chmod(0o600)
        target=self.archives/(archive+".enc");target.write_bytes(b"synthetic");target.chmod(0o600)
        return target,path
    def read(self):
        return inventory(self.a,self.history,self.archives,owner=os.getuid(),reader=lambda p:json.loads(p.read_text()))
    def test_exact_site_generation_projection(self):
        self.add(self.a,1);self.add(self.b,2)
        result=self.read();self.assertFalse(result["verified_content"])
        self.assertEqual([x["archive_id"] for x in result["archives"]],[f"{1:064x}"])
        self.assertEqual(set(result["archives"][0]),{"archive_id","files","bytes","encrypted_bytes","recorded_at"})
    def test_last_allowed_archive_remains_visible_and_selectable(self):
        # 63 -> 64 is allowed by the existing creation guard, but the
        # inventory must not lock every existing archive out at that boundary.
        for n in range(1,MAX_BACKUP_HISTORY):self.add(self.a,n)
        self.assertEqual(self.read()["history_remaining"],1)
        with patch.object(maintenance,"HISTORY",self.history),patch.object(maintenance,"exact_folder",side_effect=lambda p,m:maintenance.os.stat(p)):
            self.assertEqual(maintenance.check_history(f"{MAX_BACKUP_HISTORY:032x}"),self.history/f"{MAX_BACKUP_HISTORY:032x}")
            self.add(self.a,MAX_BACKUP_HISTORY)
            result,selected=inspected(self.a,self.history,self.archives,owner=os.getuid())
            self.assertEqual(result["history_remaining"],0)
            self.assertEqual(len(result["archives"]),MAX_BACKUP_HISTORY)
            self.assertIn(f"{MAX_BACKUP_HISTORY:064x}",selected)
            self.assertEqual(len(selected),MAX_BACKUP_HISTORY)
            with self.assertRaises(TransactionError):maintenance.check_history(f"{MAX_BACKUP_HISTORY+1:032x}")
        self.assertEqual(len(list(self.archives.iterdir())),MAX_BACKUP_HISTORY)
        self.add(self.b,MAX_BACKUP_HISTORY+1)
        with self.assertRaises(TransactionError):self.read()
    def test_slots_count_all_sites_and_rolled_back_receipts(self):
        self.add(self.a,1);target,journal=self.add(self.b,2)
        row=json.loads(journal.read_text());row["phase"]="rolled_back";row.pop("artifact")
        journal.write_text(json.dumps(row));target.unlink()
        result=self.read()
        self.assertEqual(result["history_remaining"],MAX_BACKUP_HISTORY-2)
        self.assertEqual(len(result["archives"]),1)
    def test_unknown_and_tampered_metadata_refuse(self):
        target,_=self.add(self.a,1);target.chmod(0o666)
        with self.assertRaises(TransactionError):self.read()
        target.chmod(0o600);extra=self.archives/"unknown.enc";extra.write_text("sentinel")
        with self.assertRaises(TransactionError):self.read()
        self.assertEqual(extra.read_text(),"sentinel")
    def test_pending_review_no_projection(self):
        _,path=self.add(self.a,1);row=json.loads(path.read_text());row["phase"]="review";path.write_text(json.dumps(row))
        with self.assertRaises(TransactionError):self.read()
if __name__=="__main__":unittest.main()
