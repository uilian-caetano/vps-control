import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_optional_database_plan import MariaDBPlan,RedisPlan,admission
from site_specs import SiteSpec

class OptionalDatabasePlanTests(unittest.TestCase):
    def setUp(self):
        self.a=SiteSpec('sample-a','example.com')
        self.b=SiteSpec('sample-b','other.example.com')

    def test_mariadb_literal_scope_and_socket_auth(self):
        a,b=MariaDBPlan(self.a),MariaDBPlan(self.b)
        self.assertNotEqual(a.database,b.database)
        self.assertNotEqual(a.user,b.user)
        sql=' '.join(a.sql())
        self.assertIn("IDENTIFIED VIA unix_socket",sql)
        self.assertIn("ON `vps-sample-a`.* TO 'vps-site-sample-a'@'localhost'",sql)
        for forbidden in ('IF NOT EXISTS','GRANT OPTION','ALL PRIVILEGES','FILE','PROCESS','*.*','%'):
            self.assertNotIn(forbidden,sql)
        self.assertIn('skip-networking\n',a.config())
        self.assertNotIn('password',str(a.connection()).lower())
        with self.assertRaises(ValueError):MariaDBPlan("sample;DROP DATABASE")

    def test_redis_per_site_socket_only_no_admin_commands(self):
        a,b=RedisPlan(self.a),RedisPlan(self.b)
        self.assertNotEqual(a.socket,b.socket)
        self.assertIn('port 0\n',a.redis_config())
        self.assertIn('unixsocketperm 700\n',a.redis_config())
        self.assertIn('maxmemory 32mb\n',a.redis_config())
        self.assertIn('save ""\nappendonly no\n',a.redis_config())
        self.assertIn('-@all',a.redis_config())
        for forbidden in ('+@all','+config','+module','+flushall','+replicaof','+eval'):
            self.assertNotIn(forbidden,a.redis_config())
        self.assertIn('User=vps-site-sample-a\n',a.service())
        self.assertIn('RuntimeDirectoryMode=0700\n',a.service())
        self.assertIn('MemoryMax=64M\n',a.service())
        self.assertIn('RestrictAddressFamilies=AF_UNIX\n',a.service())

    def test_capacity_uses_all_limits_not_rss_only(self):
        facts={'total':1024,'available':350,'pressure':0,'hosting_reserved':576,
               'redis_sites':1,'mariadb_active':False}
        self.assertFalse(admission(**facts,requested='mariadb')['allowed'])
        self.assertFalse(admission(**dict(facts,available=900,hosting_reserved=32,redis_sites=0),requested='mariadb')['allowed'])
        self.assertTrue(admission(**facts,requested='redis')['allowed'])
        self.assertFalse(admission(**dict(facts,redis_sites=3),requested='redis')['allowed'])
        self.assertFalse(admission(**dict(facts,pressure=10),requested='redis')['allowed'])
        self.assertFalse(admission(**dict(facts,available=100),requested='redis')['allowed'])
        self.assertTrue(admission(**dict(facts,total=4096,available=2300),requested='mariadb')['allowed'])
        with self.assertRaises(ValueError):admission(**dict(facts,hosting_reserved=None),requested='redis')
        with self.assertRaises(ValueError):admission(**dict(facts,mariadb_active=1),requested='redis')

if __name__=='__main__':unittest.main()
