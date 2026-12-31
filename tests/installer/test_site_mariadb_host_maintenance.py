import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_host_maintenance import read_material
from site_mariadb_contract import SERVICE,DROP_IN,service_drop_in
from site_optional_database_plan import MARIADB_PID,MARIADB_SOCKET,MariaDBPlan
from site_specs import SiteSpec
from site_mariadb_runtime import verify_pid
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_lite_refused_before_packages_or_service(self):
        with patch('site_mariadb_host_maintenance.total_memory',return_value=963*1024),patch('site_mariadb_host_maintenance.prove_stock') as stock,patch('site_mariadb_host_maintenance.verify_prepared') as prep:
            with self.assertRaises(TransactionError):read_material({'active':238,'rollback':237})
            stock.assert_not_called();prep.assert_not_called()
    def test_rollback_pair_requires_new_boundary(self):
        with patch('site_mariadb_host_maintenance.total_memory') as mem:
            with self.assertRaises(TransactionError):read_material({'active':237,'rollback':236})
            mem.assert_not_called()
    def test_dedicated_service_contract(self):
        body=service_drop_in()
        self.assertEqual(SERVICE,'vps-control-mariadb.service')
        self.assertTrue(DROP_IN.endswith('/'+SERVICE))
        self.assertEqual(MARIADB_SOCKET,'/run/vps-control-mariadb/mariadb.sock')
        for line in ('User=mysql','Group=mysql','MemoryMax=350M','RestrictAddressFamilies=AF_UNIX',
                     'RuntimeDirectory=vps-control-mariadb','NoNewPrivileges=yes','Environment=UMASK=0640',
                     'ExecStart=/usr/sbin/mariadbd --defaults-file=/etc/mysql/mariadb.cnf'):
            self.assertIn(line+'\n',body)
        self.assertNotIn('$MYSQLD_OPTS',body)
    def test_private_pid_and_exact_process(self):
        self.assertIn('pid-file='+MARIADB_PID+'\n',MariaDBPlan(SiteSpec('sample','sample.example.net')).config())
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);root.chmod(0o755);path=root/'mariadb.pid'
            path.write_bytes(b'1234\n');path.chmod(0o644)
            self.assertTrue(verify_pid(1234,path,uid=os.getuid(),gid=os.getgid()))
            with self.assertRaises(TransactionError):verify_pid(5678,path,uid=os.getuid(),gid=os.getgid())
            path.chmod(0o666)
            with self.assertRaises(TransactionError):verify_pid(1234,path,uid=os.getuid(),gid=os.getgid())
if __name__=='__main__':unittest.main()
