import base64,os,shutil,struct,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_specs import SiteSpec
from site_sftp_registry import change
from site_sftp_store import stage_projection
from site_sftp_sshd import generate_hostkey,verify_hostkey,effective_policy,verify_candidate,run,SSHD


def key(byte):return 'ssh-ed25519 '+base64.b64encode(struct.pack('>I',11)+b'ssh-ed25519'+struct.pack('>I',32)+byte*32).decode()

@unittest.skipUnless(os.name=='posix' and shutil.which('ssh-keygen'),'OpenSSH Linux')
class SshdTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.a=SiteSpec('alpha','alpha.test',local=True);self.b=SiteSpec('bravo','bravo.test',local=True);self.records=change(change([],self.a,1001,1001,key(b'a')),self.b,1002,1002,key(b'b'))
    def test_dedicated_hostkey_no_replacement(self):
        config=self.root/'etc';config.mkdir(mode=0o755);config.chmod(0o755);host=config/'host_ed25519';public=generate_hostkey(host);self.assertEqual(verify_hostkey(host),public);self.assertEqual(generate_hostkey(host),public);self.assertEqual(host.stat().st_mode&0o777,0o600)
        (config/'host_ed25519.pub').write_text(key(b'x')+'\n');(config/'host_ed25519.pub').chmod(0o644)
        with self.assertRaises(RuntimeError):generate_hostkey(host)
    @unittest.skipUnless(Path(SSHD).is_file(),'OpenSSH server syntax')
    def test_real_openssh_effective_policy(self):
        path=self.root/'candidate';stage_projection(path,self.records)
        probe=subprocess.run([SSHD,'-G','-f',str(path/'sshd_config')],capture_output=True,text=True)
        if probe.returncode and ('unknown option -- G' in probe.stderr or 'illegal option -- G' in probe.stderr):self.skipTest('legacy OpenSSH without -G; Debian 13 target supports it')
        self.assertEqual(probe.returncode,0,probe.stderr);self.assertTrue(verify_candidate(path,self.records))
        out=run(SSHD,'-G','-f',str(path/'sshd_config')).stdout
        self.assertTrue(effective_policy(out.replace('subsystem sftp internal-sftp','subsystem   sftp\tinternal-sftp  '),self.records))
        with self.assertRaises(RuntimeError):effective_policy(out.replace('subsystem sftp internal-sftp','subsystem sftp internal-sftp -R'),self.records)
        with self.assertRaises(RuntimeError):effective_policy(out.replace('passwordauthentication no','passwordauthentication yes'),self.records)
        with self.assertRaises(RuntimeError):effective_policy(out+'allowusers root\n',self.records)
        with self.assertRaises(RuntimeError):effective_policy(out.replace('127.0.0.1:2222','0.0.0.0:2222'),self.records)
        empty=self.root/'empty';stage_projection(empty,[]);self.assertTrue(verify_candidate(empty,[]))
