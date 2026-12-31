import sys,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_sftp_systemd import verify_listener,parse_pids,no_connections
import site_sftp_systemd as system
from site_specs import SiteSpec
from site_sftp_plan import mount_unit

class SystemdPolicyTests(unittest.TestCase):
    def test_listener_is_exact_and_exclusive(self):
        good='LISTEN 0 128 127.0.0.1:2222 0.0.0.0:* users:(("sshd",pid=1234,fd=3))\n'
        self.assertTrue(verify_listener(good,1234))
        for bad in (good.replace('127.0.0.1','0.0.0.0'),good.replace('pid=1234','pid=3333'),good.replace('fd=3','fd=3),("other",pid=22,fd=1'),good+good,''):
            with self.assertRaises(RuntimeError):verify_listener(bad,1234)
    def test_restricted_kernel_proof(self):
        good="LISTEN 0 128 127.0.0.1:2222 0.0.0.0:* ino:12345 sk:abc cgroup:/system.slice/vps-control-sftp.service <->"
        tcp="header\n  0: 0100007F:08AE 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 12345"
        self.assertTrue(system.fallback_listener(good,tcp))
        for bad in (good.replace("ino:12345","ino:23456"),good.replace("vps-control-sftp.service","ssh.service"),
                    good.replace("127.0.0.1","0.0.0.0"),good+"\n"+good):
            with self.assertRaises(RuntimeError):system.fallback_listener(bad,tcp)
        with self.assertRaises(RuntimeError):system.fallback_listener(good,tcp.replace(" 0 0 12345"," 1000 0 12345"))
        start="{ path=/usr/sbin/sshd ; argv[]=/usr/sbin/sshd -D -e -f /etc/vps-control-sftp/sshd_config ; ignore_errors=no ; start_time=x ; pid=1234 ; code=(null) ; status=0/0 }"
        self.assertTrue(system.manager_start(start,1234))
        for bad in (start.replace("pid=1234","pid=1235"),start.replace("sshd_config","other")):
            with self.assertRaises(RuntimeError):system.manager_start(bad,1234)

    def test_reloaded_systemd_execstart_requires_independent_mainpid(self):
        value="{ path=/usr/sbin/sshd ; argv[]=/usr/sbin/sshd -D -e -f /etc/vps-control-sftp/sshd_config ; ignore_errors=no ; start_time=[n/a] ; stop_time=[n/a] ; pid=0 ; code=(null) ; status=0/0 }"
        self.assertTrue(system.manager_start(value,330135,exec_main_pid=330135))
        for evidence in (None,0,330136,"330135",True):
            with self.assertRaises(RuntimeError):system.manager_start(value,330135,exec_main_pid=evidence)
        for bad in (value.replace("sshd_config","foreign"),value.replace("pid=0","pid=330136"),
                    value.replace("start_time=[n/a]","start_time=unknown"),
                    value.replace("status=0/0","status=1/0"),value+" extra"):
            with self.assertRaises(RuntimeError):system.manager_start(bad,330135,exec_main_pid=330135)
    def test_sessions_require_idle_exact_cgroup(self):
        self.assertTrue(parse_pids('1234\n',1234));self.assertTrue(no_connections(''))
        for given in ('1234\n5555\n','5555','garbage',''):
            with self.assertRaises(RuntimeError):parse_pids(given,1234)
        with self.assertRaises(RuntimeError):no_connections('ESTAB 127.0.0.1:2222 ...')

    def test_active_bind_uses_inode_proof_not_reported_what(self):
        site=SiteSpec('fixture','fixture.test',local=True);name,body=mount_unit(site)
        fields={'FragmentPath':str(system.UNIT_ROOT/name),'DropInPaths':'','Where':str(system.CHROOT/site.user/'public'),'What':'/dev/xvda3'}
        with patch.object(system,'property_value',side_effect=lambda prop,unit:fields[prop]),patch.object(system,'check_file') as file,patch.object(system,'state',return_value='active'),patch.object(system,'check_mount',return_value={'mount_id':59}) as proof:
            self.assertEqual(system.verify_mount_unit(site),name);file.assert_called_once_with(system.UNIT_ROOT/name,body.encode('ascii'));proof.assert_called_once_with(site)
            proof.side_effect=RuntimeError('inode divergente')
            with self.assertRaises(RuntimeError):system.verify_mount_unit(site)
        with patch.object(system,'property_value',side_effect=lambda prop,unit:fields[prop]),patch.object(system,'check_file'),patch.object(system,'state',return_value='inactive'):
            with self.assertRaises(RuntimeError):system.verify_mount_unit(site)
            fields['What']=site.root;self.assertEqual(system.verify_mount_unit(site),name)
