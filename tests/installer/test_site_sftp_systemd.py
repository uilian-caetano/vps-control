import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_sftp_systemd import verify_listener,parse_pids,no_connections

class SystemdPolicyTests(unittest.TestCase):
    def test_listener_is_exact_and_exclusive(self):
        good='LISTEN 0 128 127.0.0.1:2222 0.0.0.0:* users:(("sshd",pid=1234,fd=3))\n'
        self.assertTrue(verify_listener(good,1234))
        for bad in (good.replace('127.0.0.1','0.0.0.0'),good.replace('pid=1234','pid=3333'),good.replace('fd=3','fd=3),("other",pid=22,fd=1'),good+good,''):
            with self.assertRaises(RuntimeError):verify_listener(bad,1234)
    def test_sessions_require_idle_exact_cgroup(self):
        self.assertTrue(parse_pids('1234\n',1234));self.assertTrue(no_connections(''))
        for given in ('1234\n5555\n','5555','garbage',''):
            with self.assertRaises(RuntimeError):parse_pids(given,1234)
        with self.assertRaises(RuntimeError):no_connections('ESTAB 127.0.0.1:2222 ...')
