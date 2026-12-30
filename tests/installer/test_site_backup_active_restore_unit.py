import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_active_restore_unit import arguments,mount_proof,PATHS,NAME
from site_backup_cgroup import ACTIVE_RESTORE_UNIT,plan_policy,MEM
from site_hosting_transaction import TransactionError
SITE="/srv/vps-control/sites/demo"
def row(point,flags="rw",n=1):return f"{n} 0 0:1 / {point} {flags} - overlay overlay rw"
def payload(extra=()):
    return "\n".join([row("/","ro")]+[row(p,n=i+2) for i,p in enumerate((*[p for p in PATHS if not p.startswith("-")],SITE))]+list(extra))
class Unit(unittest.TestCase):
    def test_exact_selected_unit(self):
        a=arguments("demo","11111111-2222-3333-4444-555555555555")
        self.assertIn("--unit="+NAME,a)
        self.assertIn("--property=ReadWritePaths="+" ".join((*PATHS,SITE)),a)
        self.assertTrue(mount_proof(payload(),"demo"))
        self.assertEqual(plan_policy({"maximum":256*MEM,"current":32*MEM},ACTIVE_RESTORE_UNIT)["unit"],ACTIVE_RESTORE_UNIT)
    def test_denies_writable_foreign_site_config_and_cert(self):
        for path in ("/srv/vps-control/sites/other",SITE+"/public","/etc/ssh","/etc/letsencrypt","/var/lib/letsencrypt"):
            with self.assertRaises(TransactionError):mount_proof(payload([row(path)]),"demo")
        with self.assertRaises(TransactionError):mount_proof(payload([row(SITE)]),"demo")
    def test_denies_unscoped_write(self):
        with self.assertRaises(TransactionError):mount_proof(payload().replace(" / ro "," / rw "),"demo")
        with self.assertRaises(TransactionError):mount_proof(payload().replace(SITE,SITE+"-other"),"demo")
        with self.assertRaises((ValueError,RuntimeError)):arguments("../etc","11111111-2222-3333-4444-555555555555")
