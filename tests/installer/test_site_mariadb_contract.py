import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_contract import *
from site_specs import SiteSpec

class MariaDBContractTests(unittest.TestCase):
    def setUp(self):
        self.plan=MariaDBPlan(SiteSpec('sample','example.com'))
    def fixture(self):
        p=self.plan
        return [[(p.database,)],[(p.account,f"CREATE USER {p.account} IDENTIFIED VIA unix_socket WITH MAX_USER_CONNECTIONS 2")],
                [(f"GRANT USAGE ON *.* TO {p.account} IDENTIFIED VIA unix_socket WITH MAX_USER_CONNECTIONS 2",),
                 (f"GRANT {', '.join(PRIVILEGES)} ON `{p.database}`.* TO {p.account}",)],
                [(p.database,x,'NO') for x in PRIVILEGES],[(p.user,'localhost','unix_socket','2')]]
    def test_exact_contract(self):
        self.assertTrue(verify_tenant(self.plan,self.fixture()))
        self.assertTrue(verify_host([[('1',SOCKET,'67108864','25','0')],[('unix_socket','ACTIVE')],[]],memory_max=350*1024*1024,tcp_free=True))
    def test_alternative_auth_or_global_privilege_rejected(self):
        rows=self.fixture();rows[1][0]=(self.plan.account,rows[1][0][1]+' OR mysql_native_password')
        with self.assertRaises(ValueError):verify_tenant(self.plan,rows)
        rows=self.fixture();rows[2].append(('GRANT ALL ON *.* TO '+self.plan.account,))
        with self.assertRaises(ValueError):verify_tenant(self.plan,rows)
    def test_cross_db_and_grant_option_rejected(self):
        rows=self.fixture();rows[3][0]=('vps-other','SELECT','NO')
        with self.assertRaises(ValueError):verify_tenant(self.plan,rows)
        rows=self.fixture();rows[2][1]=(rows[2][1][0]+' WITH GRANT OPTION',)
        with self.assertRaises(ValueError):verify_tenant(self.plan,rows)
    def test_no_tcp_or_unbounded_memory(self):
        rows=[[('1',SOCKET,'67108864','25','0')],[('unix_socket','ACTIVE')],[]]
        with self.assertRaises(ValueError):verify_host(rows,memory_max=350*1024*1024,tcp_free=False)
        with self.assertRaises(ValueError):verify_host(rows,memory_max=0,tcp_free=True)
if __name__=='__main__':unittest.main()
