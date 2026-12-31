import hashlib,sys,unittest
from unittest.mock import Mock
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_timezone_maintenance import transaction,reconcile_text,ZONE

class TimezoneMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.text=b'Etc/UTC\n'
        self.value={'timezone':{'desired':ZONE,'ready':False},'text_sha256':hashlib.sha256(self.text).hexdigest(),'services':{'panel':'active'},'timers':{'backup':'active'}}
        self.write=Mock();self.change=Mock();self.inspect=Mock(return_value={'ready':True,'kind':'symlink'})
        self.services=Mock(return_value=self.value['services']);self.timers=Mock(return_value=self.value['timers']);self.reconcile=Mock()
    def call(self,**changes):
        args=dict(write=self.write,change=self.change,verify=self.inspect,clock_zone=lambda:ZONE,services=self.services,timers=self.timers,reconcile=self.reconcile,epoch=lambda:5,mono=lambda:5)
        args.update(changes)
        return transaction(self.value,self.text,Path('fixture.json'),**args)
    def test_exact_fixed_change_verified(self):
        self.assertEqual(self.call(),{'status':'done','timezone':ZONE})
        self.change.assert_called_once();self.reconcile.assert_called_once_with(self.text)
        self.assertEqual(self.write.call_args_list[0].args[1]['status'],'preparing')
        self.assertEqual(self.write.call_args_list[-1].args[1]['status'],'done')
    def test_partial_becomes_review_no_replay(self):
        self.inspect.return_value={'ready':False,'kind':'symlink'}
        with self.assertRaises(RuntimeError):self.call()
        self.change.assert_called_once();self.reconcile.assert_not_called()
        self.assertEqual(self.write.call_args.args[1]['status'],'review')
    def test_timer_drift_blocks_and_keeps_evidence(self):
        self.timers.return_value={'backup':'failed'}
        with self.assertRaises(RuntimeError):self.call()
        self.assertEqual(self.write.call_args.args[1]['status'],'review')
    def test_legacy_text_only_exact_replace(self):
        values=iter([self.text,(ZONE+'\n').encode()]);replace=Mock()
        reconcile_text(self.text,read=lambda:next(values),replace=replace);replace.assert_called_once()
        with self.assertRaises(RuntimeError):reconcile_text(self.text,read=lambda:b'unknown',replace=Mock())
        reconcile_text(None,read=lambda:None,replace=Mock())

if __name__=='__main__':unittest.main()
