import os,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import site_sftp_password_maintenance as m

JOB='12345678-1234-1234-1234-123456789012'

class SftpPasswordMaintenanceTests(unittest.TestCase):
    def test_refuse_without_explicit_authorization(self):
        with patch.object(m,'qa_boundary') as boundary:
            for confirm,snapshot in [(True,False),(False,True)]:
                with self.assertRaises(RuntimeError):
                    m.preflight(JOB,confirm=confirm,snapshot_confirmed=snapshot)
            boundary.assert_not_called()
    def test_proof_is_required_before_gate(self):
        with patch.object(m,'preflight') as pre,patch.object(m,'state_lock',return_value=321),patch.object(m.os,'close') as close,patch.object(m.os.path,'lexists',return_value=False),patch.object(m,'service_proof',return_value={'ssh':'active'}),patch.object(m,'install') as install,patch.object(m,'execute',return_value=JOB) as smoke,patch.object(m,'approve_locked',return_value=True) as approval:
            self.assertEqual(m.verify_and_enable(JOB,confirm=True,snapshot_confirmed=True),{'status':'done','password_ready':True})
            install.assert_called_once_with(confirm=True)
            smoke.assert_called_once_with(True,report_id=JOB,own_job=JOB,already_locked=True)
            approval.assert_called_once_with(JOB,confirm=True,own_job=JOB)
            self.assertEqual(pre.call_count,2);close.assert_called_once_with(321)
        with patch.object(m,'preflight'),patch.object(m,'state_lock',return_value=321),patch.object(m.os,'close') as close,patch.object(m.os.path,'lexists',return_value=False),patch.object(m,'service_proof',return_value={'ssh':'active'}),patch.object(m,'install'),patch.object(m,'execute',side_effect=RuntimeError('fixture review')),patch.object(m,'approve_locked') as approval:
            with self.assertRaises(RuntimeError):m.verify_and_enable(JOB,confirm=True,snapshot_confirmed=True)
            approval.assert_not_called();close.assert_called_once_with(321)
    def test_listener_drift_prevents_approval(self):
        with patch.object(m,'preflight'),patch.object(m,'state_lock',return_value=321),patch.object(m.os,'close'),patch.object(m.os.path,'lexists',return_value=False),patch.object(m,'service_proof',side_effect=[{'listeners':'old'},{'listeners':'changed'}]),patch.object(m,'install'),patch.object(m,'execute',return_value=JOB),patch.object(m,'approve_locked') as approval:
            with self.assertRaises(RuntimeError):m.verify_and_enable(JOB,confirm=True,snapshot_confirmed=True)
            approval.assert_not_called()
