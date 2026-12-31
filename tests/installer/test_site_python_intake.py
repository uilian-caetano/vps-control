import hashlib,io,os,sys,tempfile,time,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_python_intake import read_upload,TTL
from site_python_bundle import MAX_ARCHIVE

@unittest.skipUnless(os.name=='posix','private owner fixture')
class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.owner=os.geteuid();self.uid=os.geteuid() or 65534;self.gid=os.getegid() or 65534
        self.root.chmod(0o710);os.chown(self.root,self.owner,self.gid)
        self.uploads=self.root/'uploads';self.uploads.mkdir(mode=0o700);os.chown(self.uploads,self.uid,self.gid)
        self.id='a'*32;self.file=self.uploads/(self.id+'.zip')
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as z:z.writestr('application.py','app = None\n')
        self.raw=stream.getvalue();self.file.write_bytes(self.raw);self.file.chmod(0o600);os.chown(self.file,self.uid,self.gid)
        self.digest=hashlib.sha256(self.raw).hexdigest()
    def read(self,id=None,digest=None,now=None):
        return read_upload(id or self.id,digest or self.digest,self.uid,self.gid,root=self.root,owner_uid=self.owner,now=now)
    def test_private_exact_and_nonmutating(self):
        result=self.read();self.assertIn('application.py',dict(result.files));self.assertEqual(self.file.read_bytes(),self.raw)
        self.assertEqual(self.file.stat().st_mode&0o777,0o600)
    def test_id_digest_expired_and_permissions(self):
        for id in ('../outside','a'*31,'/etc/passwd'):
            with self.assertRaises(ValueError):self.read(id=id)
        with self.assertRaises(ValueError):self.read(digest='b'*64)
        with self.assertRaises(ValueError):self.read(now=time.time()+TTL+10)
        self.file.chmod(0o644)
        with self.assertRaises(ValueError):self.read()
    def test_symlink_and_hardlink_refused(self):
        target=self.uploads/'other.zip';self.file.rename(target);self.file.symlink_to(target)
        with self.assertRaises(OSError):self.read()
        self.file.unlink();os.link(target,self.file)
        with self.assertRaises(ValueError):self.read()
    def test_upload_directory_symlink_and_oversize(self):
        self.file.write_bytes(b'0'*(MAX_ARCHIVE+1))
        with self.assertRaises(ValueError):self.read()
        moved=self.root/'old';self.uploads.rename(moved);self.uploads.symlink_to(moved)
        with self.assertRaises(OSError):self.read()
