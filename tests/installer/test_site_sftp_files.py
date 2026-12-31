import base64,json,os,struct,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_specs import SiteSpec
from site_sftp_registry import change
from site_sftp_files import apply_files,verify_actual,replace


def key(byte):return 'ssh-ed25519 '+base64.b64encode(struct.pack('>I',11)+b'ssh-ed25519'+struct.pack('>I',32)+byte*32).decode()

@unittest.skipUnless(os.name=='posix','POSIX fixture')
class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);root=Path(self.temp.name);self.config=root/'config';self.units=root/'units';self.units.mkdir(mode=0o755);self.units.chmod(0o755);self.state=root/'state';self.state.mkdir(mode=0o700)
        self.a=SiteSpec('alpha','alpha.test',local=True);self.b=SiteSpec('bravo','bravo.test',local=True);self.one=change([],self.a,1001,1001,key(b'a'));self.two=change(self.one,self.b,1002,1002,key(b'b'))
    def apply(self,old,new,name,**kw):
        args={'config':self.config,'units':self.units,'stopped':lambda:True,'verify_candidate':lambda path,records:True};args.update(kw)
        return apply_files(old,new,self.state/name,**args)
    def test_install_rotation_revocation_projection_only(self):
        self.assertTrue(self.apply([],self.one,'one'));self.assertTrue(verify_actual(self.config,self.units,self.one));self.assertEqual((self.config/'keys'/self.a.user).read_text(),key(b'a')+'\n')
        self.apply(self.one,self.two,'two');self.assertTrue(verify_actual(self.config,self.units,self.two));self.assertIn('AllowUsers vps-site-alpha vps-site-bravo',(self.config/'sshd_config').read_text())
        rotated=change(self.two,self.a,1001,1001,key(b'c'));self.apply(self.two,rotated,'rotate');self.assertEqual((self.config/'keys'/self.b.user).read_text(),key(b'b')+'\n')
        self.apply(rotated,[],'revoke');self.assertTrue(verify_actual(self.config,self.units,[]));self.assertFalse((self.config/'sshd_config').exists());self.assertFalse((self.units/'vps-control-sftp.service').exists())
    def test_refuse_running_or_unmanaged_files(self):
        with self.assertRaises(RuntimeError):self.apply([],self.one,'fail',stopped=lambda:False)
        self.assertFalse(self.config.exists());(self.units/'vps-control-sftp.service').write_text('unmanaged')
        with self.assertRaises(RuntimeError):self.apply([],self.one,'foreign')
        self.assertEqual((self.units/'vps-control-sftp.service').read_text(),'unmanaged')
        (self.units/'vps-control-sftp.service').unlink();unknown=self.units/r'srv-vps\x2dcontrol-sftp-vps\x2dsite\x2dunknown-public.mount';unknown.write_text('unmanaged')
        with self.assertRaises(RuntimeError):self.apply([],self.one,'unknown')
        self.assertEqual(unknown.read_text(),'unmanaged')
    def test_restore_after_partial_failure(self):
        self.apply([],self.one,'old');real=replace;calls=[0]
        def fail_once(path,old,new):
            calls[0]+=1
            if calls[0]==2:raise RuntimeError('synthetic')
            return real(path,old,new)
        with patch('site_sftp_files.replace',side_effect=fail_once):
            with self.assertRaises(RuntimeError):self.apply(self.one,self.two,'bad')
        self.assertTrue(verify_actual(self.config,self.units,self.one));self.assertEqual(json.loads((self.state/'bad/transaction.json').read_text())['status'],'rolled_back')
