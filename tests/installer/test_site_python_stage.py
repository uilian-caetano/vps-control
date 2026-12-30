import io,json,os,sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_python_stage import stage_archive

def zip_data(entries):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as z:
        for name,body in entries:z.writestr(name,body)
    return buffer.getvalue()

@unittest.skipUnless(os.name=='posix','isolated UID fixture')
class StageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.root.chmod(0o755)
        self.uid=os.geteuid() or 65534;self.gid=os.getegid() or 65534
        self.app=self.root/'app';self.app.mkdir(mode=0o700);os.chown(self.app,self.uid,self.gid)
        self.job='f'*32;self.live=self.app/'main.py';self.live.write_bytes(b'keep live');self.live.chmod(0o600);os.chown(self.live,self.uid,self.gid)
        self.venv=self.app/'.venv';self.venv.mkdir(mode=0o700);os.chown(self.venv,self.uid,self.gid)
        self.archive=zip_data([('application.py',b'raise RuntimeError("must not execute")'),('templates/index.html',b'<p>QA</p>')])
    def run_as_site(self,raw,job=None):
        job=job or self.job
        if os.geteuid()!=0:return stage_archive(raw,self.app,job,'wsgi','a'*64,self.uid,self.gid)
        # CI root fixture: drop all groups/UID before touching candidate.
        r,w=os.pipe();pid=os.fork()
        if pid==0:
            os.close(r)
            try:
                os.setgroups([]);os.setgid(self.gid);os.setuid(self.uid)
                result=stage_archive(raw,self.app,job,'wsgi','a'*64,self.uid,self.gid)
                os.write(w,json.dumps({'ok':result}).encode())
            except BaseException as exc:os.write(w,json.dumps({'error':type(exc).__name__}).encode())
            finally:os.close(w);os._exit(0)
        os.close(w)
        with os.fdopen(r,'rb') as source:result=json.load(source)
        os.waitpid(pid,0)
        if 'error' in result:
            raise {'ValueError':ValueError,'FileExistsError':FileExistsError,'PermissionError':PermissionError,'OSError':OSError}[result['error']]()
        return result['ok']
    def test_stage_preserves_live_and_venv(self):
        result=self.run_as_site(self.archive);stage=self.app/('.deploy-'+self.job)
        self.assertEqual(result['files'],3);self.assertEqual(self.live.read_bytes(),b'keep live')
        self.assertTrue(self.venv.is_dir());self.assertEqual((stage/'uploaded_app/templates/index.html').read_bytes(),b'<p>QA</p>')
        self.assertEqual((stage/'main.py').stat().st_uid,self.uid);self.assertEqual((stage/'main.py').stat().st_mode&0o777,0o600)
        self.assertIn(b'from uploaded_app.application import app',(stage/'main.py').read_bytes())
        with self.assertRaises(FileExistsError):self.run_as_site(self.archive)
    def test_traversal_and_existing_symlink_never_mutate(self):
        with self.assertRaises(ValueError):self.run_as_site(zip_data([('application.py',b'x'),('../outside.py',b'y')]))
        self.assertFalse((self.app/('.deploy-'+self.job)).exists())
        target=self.root/'outside';target.mkdir();(self.app/('.deploy-'+self.job)).symlink_to(target)
        with self.assertRaises(FileExistsError):self.run_as_site(self.archive)
        self.assertEqual(list(target.iterdir()),[]);self.assertEqual(self.live.read_bytes(),b'keep live')
    def test_wrong_uid_refused(self):
        with self.assertRaises(ValueError):stage_archive(self.archive,self.app,self.job,'wsgi','a'*64,self.uid+1,self.gid)
