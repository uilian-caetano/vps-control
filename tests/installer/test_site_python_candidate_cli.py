import os,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import site_python_candidate_cli as cli
@unittest.skipUnless(os.name=='posix','site UID fixture')
class CandidateCliTests(unittest.TestCase):
    def test_wrong_uid_and_path_rejected(self):
        with patch.object(cli.pwd,'getpwnam',return_value=SimpleNamespace(pw_uid=os.geteuid()+1,pw_gid=os.getegid()+1)):
            with self.assertRaises(ValueError):cli.execute('snapshot','sample','a'*32,b'')
        with self.assertRaises(ValueError):cli.execute('snapshot','../bad','a'*32,b'')
        with self.assertRaises(ValueError):cli.execute('command','sample','a'*32,b'')
    def test_fixed_dispatch_and_manifest(self):
        with patch.object(cli.os,'geteuid',return_value=1001),patch.object(cli.os,'getegid',return_value=1001),patch.object(cli.pwd,'getpwnam',return_value=SimpleNamespace(pw_uid=1001,pw_gid=1001)),patch.object(cli,'snapshot',return_value={'ok':True}) as inspect:
            self.assertEqual(cli.execute('snapshot','sample','a'*32,b''),{'ok':True})
            inspect.assert_called_once_with(Path('/srv/vps-control/sites/sample/app'),'a'*32,1001,1001)
            for bad in (b'{}',b'a'*2049):
                with self.assertRaises(ValueError):cli.execute('snapshot','sample','a'*32,bad)
            with self.assertRaises(ValueError):cli.execute('switch','sample','a'*32,b'{}')
            with self.assertRaises(ValueError):cli.execute('stage','sample','a'*32,b'',protocol='shell',fingerprint='a'*64)
