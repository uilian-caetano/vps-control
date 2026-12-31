import io,json,os,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import site_python_code_swap as code
from site_python_stage import stage_archive

@unittest.skipUnless(os.name=='posix','site UID fixture')
class SwapTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.root.chmod(0o755);self.app=self.root/'app';self.app.mkdir(mode=0o700)
        self.uid=os.geteuid() or 65534;self.gid=os.getegid() or 65534;self.job='f'*32;os.chown(self.app,self.uid,self.gid)
        (self.app/'main.py').write_bytes(b'starter');(self.app/'main.py').chmod(0o600);os.chown(self.app/'main.py',self.uid,self.gid)
        self.data=self.app/'data';self.data.mkdir(mode=0o700);(self.data/'keep').write_bytes(b'data');os.chown(self.data,self.uid,self.gid);os.chown(self.data/'keep',self.uid,self.gid)
        self.venv=self.app/'.venv';self.venv.mkdir(mode=0o700);os.chown(self.venv,self.uid,self.gid)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:z.writestr('application.py','app = None\n')
        self.run_site(lambda:stage_archive(buf.getvalue(),self.app,self.job,'wsgi','a'*64,self.uid,self.gid))
        self.manifest=self.snapshot()
    def run_site(self,fn):
        if os.geteuid()!=0:return fn()
        r,w=os.pipe();pid=os.fork()
        if pid==0:
            os.close(r)
            try:
                os.setgroups([]);os.setgid(self.gid);os.setuid(self.uid)
                os.write(w,json.dumps({'ok':fn()}).encode())
            except BaseException as exc:os.write(w,json.dumps({'error':type(exc).__name__}).encode())
            finally:os.close(w);os._exit(0)
        os.close(w)
        with os.fdopen(r,'rb') as source:result=json.load(source)
        os.waitpid(pid,0)
        if 'error' in result:raise {'ValueError':ValueError,'RuntimeError':RuntimeError,'FileExistsError':FileExistsError,'OSError':OSError,'PermissionError':PermissionError}[result['error']]()
        return result['ok']
    def snapshot(self):return self.run_site(lambda:code.snapshot(self.app,self.job,self.uid,self.gid))
    def switch(self):return self.run_site(lambda:code.switch(self.app,self.job,**self.manifest,uid=self.uid,gid=self.gid))
    def restore(self):return self.run_site(lambda:code.restore(self.app,self.job,**self.manifest,uid=self.uid,gid=self.gid))
    def test_success_and_restore_preserve_data(self):
        self.assertTrue(self.switch());self.assertTrue((self.app/'uploaded_app/application.py').exists())
        self.assertTrue(self.restore());self.assertEqual((self.app/'main.py').read_bytes(),b'starter')
        self.assertFalse((self.app/'uploaded_app').exists());self.assertEqual((self.data/'keep').read_bytes(),b'data');self.assertTrue(self.venv.is_dir())
        self.assertEqual(self.snapshot(),self.manifest)
    def test_second_deploy_with_same_wrapper_restores_previous_package(self):
        self.assertTrue(self.switch())
        old=(self.app/'uploaded_app/application.py').read_bytes()
        self.job='e'*32;buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:z.writestr('application.py','app = "changed"\n')
        self.run_site(lambda:stage_archive(buf.getvalue(),self.app,self.job,'wsgi','a'*64,self.uid,self.gid))
        self.manifest=self.snapshot()
        self.assertEqual(self.manifest['previous']['main.py'],self.manifest['candidate']['main.py'])
        self.assertTrue(self.switch())
        self.assertNotEqual((self.app/'uploaded_app/application.py').read_bytes(),old)
        self.assertTrue(self.restore())
        self.assertEqual((self.app/'uploaded_app/application.py').read_bytes(),old)
    def test_partial_switch_recovers_only_exact_files(self):
        original=code.move;calls=[]
        def interrupted(name,src,dst):
            calls.append(name)
            if len(calls)==2:raise RuntimeError('synthetic interruption')
            return original(name,src,dst)
        with patch.object(code,'move',interrupted):
            with self.assertRaises(RuntimeError):self.switch()
        self.assertTrue(self.restore());self.assertEqual(self.snapshot(),self.manifest)
    def test_unknown_change_refused_without_moving_candidate(self):
        (self.app/'main.py').write_bytes(b'unknown')
        with self.assertRaises(ValueError):self.switch()
        with self.assertRaises(ValueError):self.restore()
        self.assertEqual((self.app/'main.py').read_bytes(),b'unknown')
        self.assertTrue((self.app/('.deploy-'+self.job)/'uploaded_app/application.py').exists())
