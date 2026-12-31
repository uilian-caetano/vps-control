import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_alias_unit import isolated_unit,COMMAND
from site_sftp_alias_daemon import isolated
from site_sftp_systemd import manager_start
from site_hosting_transaction import TransactionError
from site_specs import SiteSpec

class DaemonProof(unittest.TestCase):
    def test_unit_has_private_mounts_and_fixed_start(self):
        unit=isolated_unit([SiteSpec("alpha","alpha.test",local=True)])
        self.assertIn("PrivateMounts=yes\nExecStart="+COMMAND+"\n",unit)
        self.assertNotIn("ExecReload=",unit)
        self.assertIn("ExecStartPre=/usr/sbin/sshd -t -f /etc/vps-control-sftp/sshd_config",unit)
    def test_systemd_identity_must_match_exact_wrapper(self):
        value="{ path=/usr/bin/python3 ; argv[]="+COMMAND+" ; ignore_errors=no ; start_time=now ; pid=123 ; code=(null) ; status=0/0 }"
        self.assertTrue(manager_start(value,123,alias=True))
        with self.assertRaises(TransactionError):manager_start(value,123)
        with self.assertRaises(TransactionError):manager_start(value,124,alias=True)
        with self.assertRaises(TransactionError):manager_start(value.replace(" -B "," -B -c "),123,alias=True)
    def test_no_mount_without_exact_scope(self):
        with patch("site_sftp_alias_daemon.scope",side_effect=TransactionError("host recusado")), \
             patch("site_sftp_alias_daemon.run") as invoke:
            with self.assertRaises(TransactionError):isolated()
            invoke.assert_not_called()
