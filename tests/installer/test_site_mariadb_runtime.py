import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_runtime import verify_unit,all_objects,DROP_IN,VENDOR

class MariaDBRuntimeTests(unittest.TestCase):
    def state(self):
        return {'LoadState':'loaded','ActiveState':'active','UnitFileState':'enabled','FragmentPath':str(VENDOR),'DropInPaths':DROP_IN,
                'MemoryMax':str(350*1024*1024),'TasksMax':'64','RestrictAddressFamilies':'AF_UNIX'}
    def test_exact_managed_unit(self):
        self.assertTrue(verify_unit(self.state()))
        for field,value in [('MemoryMax','infinity'),('RestrictAddressFamilies','AF_UNIX AF_INET'),('DropInPaths',DROP_IN+' /tmp/unsafe.conf'),('FragmentPath','/tmp/other.service')]:
            with self.assertRaises(RuntimeError):verify_unit({**self.state(),field:value})
    def test_readonly_object_projection(self):
        def query(sql):
            if 'SCHEMA_NAME' in sql:return [('mysql',),('sys',)]
            return [('root','localhost')]
        self.assertEqual(all_objects(query),(['mysql','sys'],[('root','localhost')]))
        with self.assertRaises(RuntimeError):all_objects(lambda _: [('unexpected','extra')])
if __name__=='__main__':unittest.main()
