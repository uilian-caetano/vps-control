import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_private_namespace import propagation_private,isolate_fixture
from unittest.mock import patch
from site_hosting_transaction import TransactionError

class Tests(unittest.TestCase):
    def test_private_ancestor(self):
        data="1 0 0:1 / / rw master:10 - overlay overlay rw\n2 1 0:2 / /opt rw shared:11 - tmpfs tmpfs rw"
        self.assertTrue(propagation_private(data,"/etc/passwd"))
    def test_refuse_shared_ancestor_even_with_private_child(self):
        data="1 0 0:1 / / rw shared:3 - overlay overlay rw\n2 1 0:2 / /etc rw - tmpfs tmpfs rw"
        with self.assertRaises(TransactionError):propagation_private(data,"/etc/passwd")
    def test_refuse_shared_target(self):
        data="1 0 0:1 / / rw - overlay overlay rw\n2 1 0:2 / /etc/passwd rw shared:3 - tmpfs tmpfs rw"
        with self.assertRaises(TransactionError):propagation_private(data,"/etc/passwd")
    def test_malformed_or_missing_root(self):
        for data in ("broken","1 0 0:1 / /etc rw - overlay overlay rw"):
            with self.assertRaises(TransactionError):propagation_private(data,"/etc/passwd")

    def test_isolation_never_runs_mount_if_fixture_guard_fails(self):
        with patch("site_sftp_private_namespace.fixture_scope",side_effect=TransactionError("host recusado")), \
             patch("site_sftp_private_namespace.subprocess.run") as invoke:
            with self.assertRaises(TransactionError):isolate_fixture()
            invoke.assert_not_called()
