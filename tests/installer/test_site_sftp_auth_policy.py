import sys,shutil,subprocess,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_specs import SiteSpec
from site_sftp_plan import daemon_config,HOSTKEY
from site_sftp_auth_policy import config,pam_config,password_file,effective,PAM_SERVICE,PASSWORD_FILE

class AuthPolicyTests(unittest.TestCase):
    def setUp(self):
        self.key=SiteSpec('key-test','key.test',local=True);self.pwd=SiteSpec('pwd-test','pwd.test',local=True)
        self.entries=[(self.key,'key'),(self.pwd,'password')]
    def test_key_default_exact_and_password_only_selected(self):
        self.assertEqual(config([(self.key,'key')]),daemon_config([self.key]))
        body=config(self.entries)
        self.assertIn('PasswordAuthentication no\n',body)
        self.assertIn('Match User '+self.pwd.user+'\n',body)
        self.assertNotIn('Match User '+self.key.user,body)
        self.assertIn('AuthenticationMethods password',body)
        self.assertIn('PAMServiceName '+PAM_SERVICE,body)
        self.assertIn('DisableForwarding yes',body)
        self.assertIn('ForceCommand internal-sftp',body)
        self.assertIn('pwdfile='+PASSWORD_FILE,pam_config())
        for bad in ([(self.key,'both')],[(self.key,'key'),(self.key,'password')]):
            with self.assertRaises(RuntimeError):config(bad)
    def test_password_hash_projection_excludes_key_user(self):
        value='$2y$12$'+'A'*53
        self.assertEqual(password_file(self.entries,{self.pwd.user:value}),self.pwd.user+':'+value+'\n')
        for hashes in ({},{self.key.user:value},{self.pwd.user:'raw-password'},{self.pwd.user:value,self.key.user:value},{self.pwd.user:value+'\n'}):
            with self.assertRaises(RuntimeError):password_file(self.entries,hashes)
    @unittest.skipUnless(shutil.which('sshd'),'OpenSSH not installed')
    def test_actual_openssh_policy_when_pam_service_supported(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'sshd_config';key=Path(root)/'hostkey'
            subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(key)],check=True)
            path.write_text(config(self.entries).replace(HOSTKEY,str(key)))
            # Debian 13 QA OpenSSH supports PAMServiceName. Older runner
            # versions skip only the actual OpenSSH compatibility probe.
            for site,_ in self.entries:
                call=subprocess.run(['sshd','-T','-f',str(path),'-C','user='+site.user+',host=localhost,addr=127.0.0.1'],capture_output=True,text=True)
                if call.returncode and (('PAMServiceName' in call.stderr or 'PerSourcePenalties' in call.stderr) and ('Bad configuration' in call.stderr or 'not allowed' in call.stderr)):
                    if 'VERSION_ID="13"' in Path('/etc/os-release').read_text():self.fail('Debian 13 OpenSSH does not support PAMServiceName')
                    self.skipTest('older OpenSSH without dedicated PAM service')
                self.assertEqual(call.returncode,0,call.stderr)
                self.assertTrue(effective(call.stdout,self.entries,site.user,hostkey=str(key)))
                with self.assertRaises(RuntimeError):effective(call.stdout.replace('maxauthtries 3','maxauthtries 10'),self.entries,site.user,hostkey=str(key))
