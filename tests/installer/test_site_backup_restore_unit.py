import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_restore_unit import arguments,mount_scope
from site_backup_cgroup import membership,RESTORE_UNIT,UNIT
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_fixed_unit_and_scope(self):
        args=arguments("demo","a4a39913-5ffa-47e7-936e-dc1577b9b14f")
        self.assertIn("--unit=vps-control-site-restore-worker.service",args)
        rw=next(v for v in args if "ReadWritePaths=" in v)
        self.assertIn("/srv/vps-control/sites/demo ",rw)
        self.assertNotIn("ReadWritePaths=/srv ",rw)
        for slug in ("../other","demo other","demo/other","--property=bad"):
            with self.assertRaises(ValueError):arguments(slug,"a4a39913-5ffa-47e7-936e-dc1577b9b14f")
    def test_explicit_cgroup_only(self):
        self.assertEqual(membership("0::"+RESTORE_UNIT+"\n",RESTORE_UNIT),RESTORE_UNIT)
        with self.assertRaises(TransactionError):membership("0::"+RESTORE_UNIT+"\n")
        with self.assertRaises(TransactionError):membership("0::/system.slice/evil.service\n","/system.slice/evil.service")
    def test_exact_writable_mount(self):
        row="24 12 8:9 /srv/vps-control/sites/demo /srv/vps-control/sites/demo rw,nodev - ext4 /dev/vda rw\n"
        self.assertTrue(mount_scope(row,"demo"))
        for raw in (row.replace("rw,nodev","ro,nodev"),row+"25 24 8:9 / /srv/vps-control/sites/demo/public rw - ext4 /dev/vda rw\n"):
            with self.assertRaises(TransactionError):mount_scope(raw,"demo")
if __name__=="__main__":unittest.main()
