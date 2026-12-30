import sys,unittest
from unittest.mock import patch,Mock
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_runtime import verify_unit,all_objects,DROP_IN,SERVICE,_unit

class MariaDBRuntimeTests(unittest.TestCase):
    def state(self):
        return {'LoadState':'loaded','ActiveState':'active','UnitFileState':'enabled','FragmentPath':DROP_IN,'DropInPaths':'',
                'MemoryMax':str(350*1024*1024),'TasksMax':'64','RestrictAddressFamilies':'AF_UNIX','Names':SERVICE,
                'User':'mysql','Group':'mysql','ExecStart':'{ path=/usr/sbin/mariadbd ; argv[]=/usr/sbin/mariadbd --defaults-file=/etc/mysql/mariadb.cnf ; }',
                'Environment':'','EnvironmentFiles':'','MainPID':'123'}
    def test_exact_managed_unit(self):
        self.assertTrue(verify_unit(self.state()))
        for field,value in [('MemoryMax','infinity'),('RestrictAddressFamilies','AF_UNIX AF_INET'),('DropInPaths',DROP_IN+' /tmp/unsafe.conf'),('FragmentPath','/tmp/other.service')]:
            with self.assertRaises(RuntimeError):verify_unit({**self.state(),field:value})
    def test_complete_show_includes_proven_empty_properties(self):
        state=self.state()
        with patch('site_mariadb_runtime.subprocess.run',return_value=Mock(stdout=''.join(f'{k}={v}\n' for k,v in state.items()))) as call:
            self.assertEqual(_unit(),state)
            self.assertIn('--all',call.call_args.args[0])
        for absent in ('DropInPaths','Environment','EnvironmentFiles'):
            with patch('site_mariadb_runtime.subprocess.run',return_value=Mock(stdout=''.join(f'{k}={v}\n' for k,v in state.items() if k!=absent))):
                with self.assertRaises(RuntimeError):_unit()
        with patch('site_mariadb_runtime.subprocess.run',return_value=Mock(stdout=''.join(f'{k}={v}\n' for k,v in state.items())+'Environment=\n')):
            with self.assertRaises(RuntimeError):_unit()
    def test_readonly_object_projection(self):
        def query(sql):
            if 'SCHEMA_NAME' in sql:return [('mysql',),('sys',)]
            return [('root','localhost')]
        self.assertEqual(all_objects(query),(['mysql','sys'],[('root','localhost')]))
        with self.assertRaises(RuntimeError):all_objects(lambda _: [('unexpected','extra')])
if __name__=='__main__':unittest.main()
