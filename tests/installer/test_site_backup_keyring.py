import os,sys,tempfile,unittest,hashlib
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_keyring import Keyring,generation,cipher_account,CIPHER
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name)
        self.identity={'slug':'backup','domain':'backup.test','site_id':1,'created_at':1,'uid':1000,'runtime':'php'}
        self.k=Keyring(self.root,os.geteuid())
    def test_create_fd_same_generation_no_overwrite(self):
        a=self.k.create(self.identity,confirmed=True)
        self.assertEqual(a,self.k.inspect(self.identity))
        fd=self.k.open_verified(self.identity,a)
        try:
            self.assertFalse(os.get_inheritable(fd))
            self.assertEqual(hashlib.sha256(os.read(fd,32)).hexdigest(),a)
            self.assertEqual(os.read(fd,1),b'')
            with self.assertRaises(OSError):os.write(fd,b'x')
        finally:os.close(fd)
        with self.assertRaises(FileExistsError):self.k.create(self.identity,confirmed=True)
        self.assertEqual(self.k.inspect({**self.identity,'runtime':'python-wsgi'}),a)
        with self.assertRaises(FileNotFoundError):self.k.inspect({**self.identity,'created_at':2})
    def test_confirmed_wrong_key_and_mode(self):
        with self.assertRaises(TransactionError):self.k.create(self.identity)
        self.k.create(self.identity,confirmed=True)
        with self.assertRaises(TransactionError):self.k.open_verified(self.identity,'0'*64)
        (self.root/(generation(self.identity)+'.key')).chmod(0o644)
        with self.assertRaises(TransactionError):self.k.inspect(self.identity)
    def test_symlink_and_hardlink_refused(self):
        dst=self.root/(generation(self.identity)+'.key')
        external=self.root/'other';external.write_bytes(b'x'*32);external.chmod(0o600)
        dst.symlink_to(external)
        with self.assertRaises(OSError):self.k.inspect(self.identity)
        dst.unlink();os.link(external,dst)
        with self.assertRaises(TransactionError):self.k.inspect(self.identity)
    def test_cipher_uid_private_not_site_or_group_shared(self):
        u=SimpleNamespace(pw_name=CIPHER,pw_uid=1001,pw_gid=1001,pw_shell='/usr/sbin/nologin')
        g=SimpleNamespace(gr_name=CIPHER,gr_gid=1001,gr_mem=[])
        self.assertEqual(cipher_account(self.identity,account=u,group=g,accounts=[u],groups=[g]),(1001,1001))
        with self.assertRaises(TransactionError):cipher_account({**self.identity,'uid':1001},account=u,group=g,accounts=[u],groups=[g])
        outsider=SimpleNamespace(pw_name='outsider',pw_uid=1002,pw_gid=1001)
        with self.assertRaises(TransactionError):cipher_account(self.identity,account=u,group=g,accounts=[u,outsider],groups=[g])
if __name__=='__main__':unittest.main()
