import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_receipt import check_listeners
class Receipt(unittest.TestCase):
    def test_only_exact_pid_endpoints(self):
        wanted=["127.0.0.1:2222","192.0.2.10:2222"]
        rows='LISTEN 0 128 127.0.0.1:2222 0.0.0.0:* users:(("sshd",pid=99,fd=4))\nLISTEN 0 128 192.0.2.10:2222 0.0.0.0:* users:(("sshd",pid=99,fd=5))'
        self.assertTrue(check_listeners(rows,99,wanted))
        for bad in (rows.replace("pid=99,fd=5","pid=98,fd=5"),rows.replace("192.0.2.10:2222","0.0.0.0:2222"),rows+"\n"+rows,rows.splitlines()[0]):
            with self.assertRaises(ValueError):check_listeners(bad,99,wanted)
