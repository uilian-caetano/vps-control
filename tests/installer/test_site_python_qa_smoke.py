import sys,unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import site_python_qa_smoke as smoke
import site_python_ready as ready

JOB='12345678-1234-1234-1234-123456789012'

class PythonQaSmokeTests(unittest.TestCase):
    def test_fixture_only_accepts_synthetic_guard_and_fixed_protocol(self):
        guard='/srv/vps-control/sites/pyqa1234abcd/data/guard.txt'
        for protocol in ('wsgi','asgi'):
            source=smoke.fixture_source(protocol,guard)
            compile(source,'fixture','exec')
            self.assertIn(b'AF_INET',source)
        for protocol,path in [('wsgi','/etc/shadow'),('other',guard),('asgi','/srv/vps-control/sites/existing/data/guard.txt')]:
            with self.assertRaises(RuntimeError):smoke.fixture_source(protocol,path)
    def test_evidence_requires_uid_and_every_isolation_result(self):
        value={'uid':101,'own_data':True,'other_denied':True,'app_readonly':True,'inet_denied':True}
        self.assertTrue(smoke.verify_evidence(value,101))
        for key in value:
            with self.assertRaises(RuntimeError):smoke.verify_evidence(value|{key:False},101)
        with self.assertRaises(RuntimeError):smoke.verify_evidence(value,102)
    def test_preflight_refuses_without_explicit_snapshot(self):
        with patch.object(smoke,'qa_boundary') as qa:
            for confirm,snapshot in [(True,False),(False,True)]:
                with self.assertRaises(RuntimeError):smoke.preflight(JOB,confirm=confirm,snapshot_confirmed=snapshot)
            qa.assert_not_called()
    def test_approval_requires_successful_real_smoke(self):
        with patch.object(ready,'preflight'),patch.object(ready,'state_lock',return_value=321),patch.object(ready.os,'close') as close,patch.object(ready.os.path,'lexists',return_value=False),patch.object(ready,'verify_under_locks',side_effect=RuntimeError('review')),patch.object(ready,'journal') as journal,patch.object(ready,'publish') as publish:
            with self.assertRaises(RuntimeError):ready.verify_and_enable(JOB,confirm=True,snapshot_confirmed=True)
            journal.assert_not_called();publish.assert_not_called();close.assert_called_once_with(321)

    def test_marker_binds_exact_report_and_compatible_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);root.chmod(0o700);marker=root/'ready.json'
            self.assertFalse(ready.check(path=marker,reports=root))
            value={'version':1,'report':JOB,'sha256':'a'*64,'build':'000200'}
            marker.write_text(json.dumps(value));marker.chmod(0o600)
            with patch.object(ready,'smoke_report',return_value=({'build':'000200'},'a'*64)),patch.object(ready,'prerequisites',return_value={'active':200,'rollback':199}):
                self.assertTrue(ready.check(path=marker,reports=root))
                marker.write_text(json.dumps(value|{'sha256':'b'*64}))
                with self.assertRaises(RuntimeError):ready.check(path=marker,reports=root)
