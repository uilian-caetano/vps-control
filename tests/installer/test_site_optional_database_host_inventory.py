import sys,tempfile,unittest
from unittest.mock import Mock
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_optional_database_host_inventory import combined,maria_boundary,require_site_without_persistent_db,alias_identity,guard_site_removal,VENDOR
from site_hosting_transaction import TransactionError

def inactive(name):return {'LoadState':'masked','ActiveState':'inactive'}
def active(name):
    if name in ('mariadb.service','mysql.service'):
        return {'LoadState':'loaded','ActiveState':'active','FragmentPath':str(VENDOR)}
    return inactive(name)
def alias(name):return {**active(name),'Id':'mariadb.service','Names':'mariadb.service mysql.service'}

class Tests(unittest.TestCase):
    def combined(self,**kw):
        args=dict(stock_reader=active,alias_reader=alias,redis_proof=lambda _:128,maria_proof=lambda _:350,boundary=lambda:True,ports=lambda:True)
        args.update(kw)
        return combined(None,**args)
    def test_partial_boundary(self):
        paths=[Path('/fixture')/str(i) for i in range(4)]
        for n in range(1,4):
            with self.assertRaises(TransactionError):maria_boundary(host=paths[0],tenants=paths[1],config=paths[2],drop_in=paths[3],exists=lambda p:p in paths[:n])
        self.assertFalse(maria_boundary(exists=lambda _:False))
        self.assertTrue(maria_boundary(exists=lambda _:True))
    def test_verified_aggregate_and_refusal(self):
        self.assertEqual(self.combined().total,478)
        self.assertEqual(self.combined(stock_reader=inactive,boundary=lambda:False).total,128)
        for kw in ({'boundary':lambda:False},{'alias_reader':lambda n:{**alias(n),'Id':'mysql.service'}},
                   {'maria_proof':lambda _:0},{'ports':lambda:False},{'stock_reader':lambda n:{'LoadState':'loaded','ActiveState':'active'}}):
            with self.assertRaises(TransactionError):self.combined(**kw)
    def test_fixed_alias_reader_and_strict_output(self):
        body='\n'.join(f'{k}={v}' for k,v in alias('mariadb.service').items())
        run=Mock(return_value=SimpleNamespace(stdout=body))
        self.assertEqual(alias_identity('mysql.service',runner=run),alias('mysql.service'))
        self.assertEqual(run.call_args.args[0][0:2],['/usr/bin/systemctl','show'])
        self.assertEqual(run.call_args.args[0][-1],'mysql.service')
        with self.assertRaises(TransactionError):alias_identity('ssh.service',runner=run)
        run.return_value=SimpleNamespace(stdout=body+'\nId=mysql.service')
        with self.assertRaises(TransactionError):alias_identity('mysql.service',runner=run)
        run.return_value=SimpleNamespace(stdout=body+'\nUnexpected=value')
        with self.assertRaises(TransactionError):alias_identity('mysql.service',runner=run)
    def test_removal_guard_never_reads_db_without_managed_boundary(self):
        stock=Mock(side_effect=AssertionError('unnecessary systemctl'))
        self.assertTrue(guard_site_removal('demo',boundary=lambda:False,stock_reader=stock))
        stock.assert_not_called()
        with self.assertRaises(TransactionError):guard_site_removal('demo',boundary=lambda:True,stock_reader=inactive)
        with self.assertRaises(TransactionError):guard_site_removal('demo',boundary=lambda:True,stock_reader=active,alias_reader=alias,port_check=lambda:False)
    def test_persistent_db_removal_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp);q=directory/'demo.json';q.touch()
            with self.assertRaises(TransactionError):require_site_without_persistent_db('demo',tenants=directory,boundary=lambda:True,prove=lambda:350)
            self.assertTrue(require_site_without_persistent_db('other',tenants=directory,boundary=lambda:True,prove=lambda:350))
            with self.assertRaises(TransactionError):require_site_without_persistent_db('other',tenants=directory,boundary=lambda:True,prove=lambda:0)
if __name__=='__main__':unittest.main()
