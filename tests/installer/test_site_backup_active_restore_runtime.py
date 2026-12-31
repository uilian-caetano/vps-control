import sys,unittest
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_active_restore_runtime import contract
from site_backup_active_restore_recovery import choose_scopes
from site_backup_active_request import contract as handoff,result_contract
from site_hosting_transaction import TransactionError

BASE={"action":"backup-active-restore-plan","slug":"demo","fingerprint":"a"*64,"archive_id":"b"*64}
APPLY={**BASE,"action":"backup-active-restore-apply","approval":"c"*64,"downtime":True,"snapshot":True}
SCOPES={"public":{"original":[4,10],"candidate":[4,11]},"data":{"original":[4,12],"candidate":[4,13]}}
PLAN={"site":{"slug":"demo","domain":"demo.test","site_id":1,"created_at":100,"uid":1000,"runtime":"php"},
      **{k:"a"*64 for k in ("archive_id","manifest_sha256","fingerprint","release","protected")},"scopes":SCOPES}
OLD={n:r["original"] for n,r in SCOPES.items()}
NEW={n:r["candidate"] for n,r in SCOPES.items()}
SWAPPED={n:{"original":r["candidate"],"candidate":r["original"]} for n,r in SCOPES.items()}
TX={"phase":"done","completed":["data","public"],"plan":PLAN}

class Tests(unittest.TestCase):
    def test_contract_and_receipt(self):
        self.assertEqual(contract(BASE),BASE);self.assertEqual(handoff(APPLY),APPLY)
        for p in ({**APPLY,"downtime":False},{**APPLY,"snapshot":False},{**BASE,"archive_id":"bad"},{**BASE,"command":"id"}):
            with self.assertRaises((RuntimeError,ValueError)):handoff(p)
        result={"status":"done","site":"demo","archive_id":"b"*64,"originals_preserved":True}
        self.assertEqual(result_contract(APPLY,result),result)
        with self.assertRaises(TransactionError):result_contract(APPLY,{**result,"originals_preserved":False})
    def test_parent_only_resumes_pinned_scopes(self):
        self.assertEqual(choose_scopes(OLD,OLD,None),"review")
        self.assertEqual(choose_scopes(OLD,NEW,TX,pair_observed=SWAPPED),"done")
        self.assertEqual(choose_scopes(OLD,OLD,{**TX,"phase":"rolled_back","completed":[]},pair_observed=SCOPES),"rolled_back")
        for tx,observed,paired,reverse in (
            ({**TX,"phase":"swapping"},NEW,SWAPPED,None),
            (TX,{**OLD,"data":NEW["data"]},SWAPPED,None),
            (TX,NEW,SCOPES,None),(TX,NEW,SWAPPED,{"phase":"review"})):
            with self.assertRaises(TransactionError):choose_scopes(OLD,observed,tx,pair_observed=paired,reverse=reverse)
