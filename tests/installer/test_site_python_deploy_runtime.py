import sys,unittest
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import site_python_deploy_runtime as runtime
from site_specs import SiteSpec
from site_publication_plan import PublicationTarget
from site_python_code_swap import digest

TARGET=PublicationTarget(1,100,SiteSpec('sample','example.com'),('example.com',),'python-wsgi')
PARTS={'main.py':'b'*64,'uploaded_app':None}

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        with patch.object(runtime.Runtime,'candidate',return_value={'domains':['example.com']}):
            self.r=runtime.Runtime(TARGET,set(),{'active':208,'rollback':207})
    def test_stop_and_start_touch_only_own_units(self):
        with patch.object(self.r,'exact') as exact,patch.object(runtime,'ctl') as ctl,patch.object(runtime,'state',return_value='inactive'),patch.object(runtime.os.path,'lexists',return_value=False):
            self.assertTrue(self.r.stop({}));ctl.assert_called_once_with('stop','vps-python-sample.socket','vps-python-sample.service')
            self.assertTrue(self.r.start({}));self.assertEqual(ctl.call_args.args,('start','vps-python-sample.socket'))
    def test_cli_uses_fixed_unprivileged_helper(self):
        with patch.object(runtime.subprocess,'run',return_value=Mock(stdout=b'{"done":true}')) as run:
            self.assertEqual(self.r.cli('restore','a'*32,b'{}'),{'done':True})
            args=run.call_args.args[0];self.assertEqual(args[:7],['/usr/sbin/runuser','-u','vps-site-sample','--','/usr/bin/python3','-I','-B'])
            self.assertFalse(run.call_args.kwargs.get('shell',False));self.assertEqual(args[-3:],['restore','sample','a'*32])
        with self.assertRaises(RuntimeError):self.r.cli('command','a'*32)
    def test_verification_checks_root_response_and_alias_marker(self):
        with patch.object(self.r,'exact',return_value=b'cert'),patch.object(self.r,'cli',return_value=PARTS),patch.object(runtime,'probe') as root,patch.object(runtime,'probe_socket') as socket,patch.object(runtime,'probe_https_path') as https,patch.object(runtime,'probe_redirect') as redirect:
            self.assertTrue(self.r.verify({'job':'a'*32},digest(PARTS)))
            root.assert_called_once_with(self.r.app);socket.assert_called_once();https.assert_called_once();redirect.assert_called_once()
            with self.assertRaises(RuntimeError):self.r.verify({'job':'a'*32},'c'*64)
