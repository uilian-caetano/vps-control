import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_host_maintenance import read_material
from site_mariadb_contract import SERVICE,DROP_IN,service_drop_in
from site_optional_database_plan import MARIADB_SOCKET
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
                     'RuntimeDirectory=vps-control-mariadb','NoNewPrivileges=yes',
                     'ExecStart=/usr/sbin/mariadbd --defaults-file=/etc/mysql/mariadb.cnf'):
            self.assertIn(line+'\n',body)
        self.assertNotIn('$MYSQLD_OPTS',body)
if __name__=='__main__':unittest.main()
