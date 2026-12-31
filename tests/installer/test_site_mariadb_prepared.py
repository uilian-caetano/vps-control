import os,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_mariadb_prepared import metadata_tree,issue,verify,material,PACKAGES,MASKS,package_versions,mask_states,verify_prepared,prove_private_group,issue_after_fresh
from site_hosting_transaction import TransactionError

class ReceiptTests(unittest.TestCase):
    def material(self):
        return dict(packages=dict.fromkeys(PACKAGES,'1:11.8.1-1'),masks=dict.fromkeys(MASKS,'masked-inactive'),
                    tree={'entries':3,'sha256':'a'*64})
    def test_never_adopts_preexisting(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'receipt.json';args=self.material()
            with self.assertRaises(TransactionError):issue(path,fresh_before=False,**args)
            self.assertFalse(path.exists())
            issue(path,fresh_before=True,**args)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            self.assertTrue(verify(path,**args))
            with self.assertRaises((FileExistsError,TransactionError)):issue(path,fresh_before=True,**args)
            with self.assertRaises(TransactionError):verify(path,**{**args,'tree':{'entries':3,'sha256':'b'*64}})
            with self.assertRaises(TransactionError):material(**{**args,'masks':dict.fromkeys(MASKS,'active')})
    def test_package_and_mask_queries_fixed(self):
        runner=Mock(return_value=SimpleNamespace(stdout='installed\t1:11.8.1-1\n'))
        self.assertEqual(package_versions(runner=runner),dict.fromkeys(PACKAGES,'1:11.8.1-1'))
        self.assertEqual([c.args[0][-1] for c in runner.call_args_list],list(PACKAGES))
        runner.return_value=SimpleNamespace(stdout='config-files\t1:11.8.1-1\n')
        with self.assertRaises(TransactionError):package_versions(runner=runner)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in MASKS:(root/name).symlink_to('/dev/null')
            runner=Mock(return_value=SimpleNamespace(stdout='LoadState=masked\nActiveState=inactive\n'))
            self.assertEqual(mask_states(folder=root,runner=runner),dict.fromkeys(MASKS,'masked-inactive'))
            runner.return_value=SimpleNamespace(stdout='LoadState=masked\nActiveState=active\n')
            with self.assertRaises(TransactionError):mask_states(folder=root,runner=runner)
            (root/MASKS[0]).unlink();(root/MASKS[0]).symlink_to('/tmp/untrusted')
            with self.assertRaises(TransactionError):mask_states(folder=root,runner=runner)
    def test_mysql_group_separately_proved(self):
        mysql=SimpleNamespace(pw_name='mysql',pw_uid=1234,pw_gid=1234)
        def group(_):return SimpleNamespace(gr_name='mysql',gr_gid=1234,gr_mem=['mysql'])
        self.assertTrue(prove_private_group(mysql,group=group,accounts=lambda:[mysql]))
        intruder=SimpleNamespace(pw_name='other',pw_gid=1234)
        with self.assertRaises(TransactionError):prove_private_group(mysql,group=group,accounts=lambda:[mysql,intruder])
        with self.assertRaises(TransactionError):prove_private_group(mysql,group=lambda _:SimpleNamespace(gr_name='mysql',gr_gid=1234,gr_mem=['other']),accounts=lambda:[mysql])
    def test_receipt_binds_exact_apt_plan_and_cannot_be_minted_late(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'receipt.json';args=self.material()
            planned=[(name,version) for name,version in args['packages'].items()]
            probe=Mock(return_value=args)
            with self.assertRaises(TransactionError):issue_after_fresh(path,fresh_before=False,planned=planned,inspect=probe)
            probe.assert_not_called()
            with self.assertRaises(TransactionError):issue_after_fresh(path,fresh_before=True,planned=planned[:-1],inspect=probe)
            probe.assert_not_called()
            mismatched={**args,'packages':{**args['packages'],'mariadb-server':'1:11.8.2-1'}}
            with self.assertRaises(TransactionError):issue_after_fresh(path,fresh_before=True,planned=planned,inspect=lambda:mismatched)
            self.assertFalse(path.exists())
            issue_after_fresh(path,fresh_before=True,planned=planned,inspect=probe)
            self.assertTrue(verify(path,**args))
            probe.reset_mock()
            with self.assertRaises(TransactionError):issue_after_fresh(path,fresh_before=True,planned=planned,inspect=probe)
            probe.assert_not_called()
    def test_missing_receipt_never_inspects_or_mints(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'receipt.json';probe=Mock(side_effect=AssertionError('unexpected proof'))
            with self.assertRaises(TransactionError):verify_prepared(path,inspect=probe)
            probe.assert_not_called();self.assertFalse(path.exists())
    def test_metadata_snapshot_refuses_unsafe_and_changed_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            uid,gid=(1234,1234) if os.geteuid()==0 else (os.geteuid(),os.getegid())
            root=Path(tmp)/'mysql';root.mkdir(mode=0o750)
            file=root/'fixture';file.write_bytes(b'fresh');file.chmod(0o640)
            if os.geteuid()==0:
                os.chown(root,uid,gid);os.chown(file,uid,gid)
            before=metadata_tree(root,uid=uid,gid=gid);self.assertEqual(before['entries'],2)
            file.write_bytes(b'changed');self.assertNotEqual(before,metadata_tree(root,uid=uid,gid=gid))
            link=root/'link';link.symlink_to(file)
            with self.assertRaises(TransactionError):metadata_tree(root,uid=uid,gid=gid)
            link.unlink();os.link(file,link)
            with self.assertRaises(TransactionError):metadata_tree(root,uid=uid,gid=gid)
            link.unlink();file.chmod(0o660)
            with self.assertRaises(TransactionError):metadata_tree(root,uid=uid,gid=gid)
            self.assertEqual(metadata_tree(root,uid=uid,gid=gid,private_group=True)['entries'],2)
            sub=root/'unsafe';sub.mkdir(mode=0o770);sub.chmod(0o770)
            if os.geteuid()==0:os.chown(sub,uid,gid)
            with self.assertRaises(TransactionError):metadata_tree(root,uid=uid,gid=gid,private_group=True)
            sub.rmdir();file.chmod(0o666)
            with self.assertRaises(TransactionError):metadata_tree(root,uid=uid,gid=gid,private_group=True)
if __name__=='__main__':unittest.main()
