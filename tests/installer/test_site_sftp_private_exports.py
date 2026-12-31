"""Private SFTP snapshot, framing and filesystem boundary regressions."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))

import os, pathlib, tempfile, unittest, sqlite3
from site_sftp_private_scope import capture,check_names
@unittest.skipIf(os.geteuid()==0, "site-UID tests run separately as unprivileged user")
class Scope(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=pathlib.Path(self.temp.name);self.root=self.base/'site';self.root.mkdir(0o750)
        self.stage=self.base/'stage';self.stage.mkdir(0o700)
        (self.root/'data').mkdir(0o700);(self.root/'log').mkdir(0o700)
        path=self.root/'data'/'sample.sqlite3'
        db=sqlite3.connect(path)
        db.execute('create table t (a text)');db.execute('insert into t values (?)',('ok',));db.commit();db.close();path.chmod(0o600)
        log=self.root/'log'/'application.log';log.write_text('test log\n');log.chmod(0o600)
    def run_capture(self,dbs,logs,limit=1024*1024):
        return capture(self.root,self.stage,os.geteuid(),os.getegid(),dbs,logs,guard=lambda:True,max_bytes=limit)
    def test_database_and_logs(self):
        result=self.run_capture(['sample.sqlite3'],['application.log']);self.assertGreater(result['bytes'],0)
        db=sqlite3.connect(self.stage/'data'/'sample.sqlite3')
        self.assertEqual(db.execute('select a from t').fetchall(),[('ok',)]);db.close()
        self.assertEqual((self.stage/'logs'/'application.log').read_text(),'test log\n')
    def test_committed_wal_snapshot(self):
        source=self.root/'data'/'sample.sqlite3'
        marker='cdns committed WAL application row'
        writer=sqlite3.connect(source)
        try:
            self.assertEqual(writer.execute('PRAGMA journal_mode=WAL').fetchone(),('wal',))
            writer.execute('PRAGMA wal_autocheckpoint=0')
            writer.execute('insert into t values (?)',(marker,));writer.commit()
            wal=source.with_name(source.name+'-wal')
            before=(source.read_bytes(),wal.read_bytes())
            self.assertNotIn(marker.encode(),before[0]);self.assertIn(marker.encode(),before[1])
            self.run_capture(['sample.sqlite3'],['application.log'])
            copied=self.stage/'data'/'sample.sqlite3'
            with sqlite3.connect('file:'+str(copied)+'?mode=ro',uri=True) as db:
                self.assertEqual(db.execute('select a from t order by rowid').fetchall(),[('ok',),(marker,)])
            self.assertEqual((source.read_bytes(),wal.read_bytes()),before)
            self.assertEqual((self.stage/'logs'/'application.log').read_text(),'test log\n')
        finally:writer.close()
    def test_invalid_names(self):
        for db,log in [(['../sample'],[]),(['sample.sqlite3','sample.sqlite3'],[]),([],['/var/log/syslog'])]:
            with self.assertRaises(RuntimeError):check_names(db,log)
    def test_refuse_symlink_db(self):
        path=self.root/'data'/'fake.sqlite3';path.symlink_to(self.root/'data'/'sample.sqlite3')
        with self.assertRaises((RuntimeError,ValueError)):self.run_capture(['fake.sqlite3'],[])
    def test_refuse_small_limit(self):
        with self.assertRaises(RuntimeError):self.run_capture(['sample.sqlite3'],[],16)


import io,os,pathlib,tempfile,unittest
from site_sftp_private_frames import header,receive,emit

class Frames(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.stage=pathlib.Path(self.temp.name)/'supervisor';self.stage.mkdir(0o700)
        self.fd=os.open(self.stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);self.addCleanup(os.close,self.fd)
    def recv(self,blob,dbs,logs,cap=65536):
        return receive(io.BytesIO(blob),self.fd,dbs,logs,max_bytes=cap,guard=lambda:True)
    @unittest.skipIf(os.geteuid()==0, "site-UID fixture requires non-root")
    def test_round_trip(self):
        s=Scope();s.setUp();self.addCleanup(s.doCleanups)
        s.run_capture(['sample.sqlite3'],['application.log'])
        stream=io.BytesIO();emit(s.stage,stream,['sample.sqlite3'],['application.log'],max_bytes=65536)
        result=self.recv(stream.getvalue(),['sample.sqlite3'],['application.log'])
        self.assertEqual(len(result['entries']),2)
        self.assertEqual((self.stage/'data'/'sample.sqlite3').read_bytes(),(s.stage/'data'/'sample.sqlite3').read_bytes())
        self.assertEqual((self.stage/'logs'/'application.log').read_text(),'test log\n')
    def test_path_escape(self):
        with self.assertRaises(RuntimeError):self.recv(header({'path':'../../etc/passwd','size':0}),[],['application.log'])
    def test_oversize(self):
        with self.assertRaises(RuntimeError):self.recv(header({'path':'logs/application.log','size':65537}),[],['application.log'])
    def test_bad_sqlite_header(self):
        with self.assertRaises(RuntimeError):self.recv(header({'path':'data/sample.sqlite3','size':3})+b'abc', ['sample.sqlite3'],[])
    def test_truncated(self):
        with self.assertRaises(RuntimeError):self.recv(header({'path':'logs/application.log','size':8})+b'abc',[],['application.log'])
    def test_trailing_data(self):
        with self.assertRaises(RuntimeError):self.recv(header({'end':True,'total':0})+b'x',[],[])


import io,os,pathlib,tempfile,unittest
from site_sftp_private_frames import emit,receive
from site_sftp_private_projection import manifest,seal,verify_tree,publish_initial,withdraw,remove_sealed
@unittest.skipIf(os.geteuid()==0, "projection model runs separately as unprivileged user")
class Projection(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.stage=pathlib.Path(self.temp.name)/'supervisor';self.stage.mkdir(0o700)
        scope=Scope();scope.setUp();self.addCleanup(scope.doCleanups)
        scope.run_capture(['sample.sqlite3'],['application.log'])
        stream=io.BytesIO();emit(scope.stage,stream,['sample.sqlite3'],['application.log'],max_bytes=65536)
        stream.seek(0);fd=os.open(self.stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:r=receive(stream,fd,['sample.sqlite3'],['application.log'],max_bytes=65536,guard=lambda:True)
        finally:os.close(fd)
        self.m=manifest('sample-site',os.geteuid(),os.getegid(),['sample.sqlite3'],['application.log'],r)
    def test_seal(self):
        self.assertTrue(seal(self.stage,self.m,guard=lambda:True))
        self.assertTrue(verify_tree(self.stage,self.m,sealed=True))
        self.assertEqual((self.stage/'logs'/'application.log').stat().st_mode&0o777,0o440)
    def test_publish_and_withdraw(self):
        home=pathlib.Path(self.temp.name)/'chroot';home.mkdir(0o755);(home/'public').mkdir()
        self.assertTrue(seal(self.stage,self.m,guard=lambda:True))
        self.assertTrue(publish_initial(self.stage,home,self.m,guard=lambda:True))
        self.assertTrue(verify_tree(home/'private',self.m,sealed=True))
        receipt=withdraw(home,self.stage,site='sample-site',uid=os.geteuid(),gid=os.getegid(),guard=lambda:True)
        self.assertEqual(receipt,self.m);self.assertFalse((home/'private').exists())
        self.assertTrue(remove_sealed(self.stage,receipt,guard=lambda:True))
        self.assertFalse(self.stage.exists());self.assertTrue((home/'public').exists())
    def test_refuse_extra_files(self):
        (self.stage/'data'/'secret').write_text('no')
        with self.assertRaises(RuntimeError):seal(self.stage,self.m,guard=lambda:True)
    def test_refuse_changed_data(self):
        (self.stage/'logs'/'application.log').write_text('x')
        with self.assertRaises(RuntimeError):seal(self.stage,self.m,guard=lambda:True)
    def test_refuse_symlink(self):
        p=self.stage/'logs'/'application.log';p.unlink();p.symlink_to('/etc/passwd')
        with self.assertRaises(OSError):seal(self.stage,self.m,guard=lambda:True)


import io,os,pathlib,tempfile,unittest
from site_sftp_private_child import produce
from site_sftp_private_frames import read_header,receive
@unittest.skipIf(os.geteuid()==0, "site-UID tests run separately as unprivileged user")
class Child(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)/'site';self.root.mkdir(0o750)
        self.stage=pathlib.Path(self.temp.name)/'supervisor';self.stage.mkdir(0o700)
    def test_prepares_empty_site(self):
        output=io.BytesIO();produce(self.root,output,os.geteuid(),os.getegid(),65536)
        output.seek(0);catalog=read_header(output)
        self.assertEqual(catalog,{'databases':[],'logs':['application.log']})
        fd=os.open(self.stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:r=receive(output,fd,**{'dbs':catalog['databases'],'logs':catalog['logs']},max_bytes=65536,guard=lambda:True)
        finally:os.close(fd)
        self.assertEqual(r['bytes'],0)
        self.assertTrue((self.root/'data').is_dir());self.assertTrue((self.root/'log'/'application.log').is_file())
    def test_refuses_alias(self):
        (self.root/'data').symlink_to(self.stage)
        with self.assertRaises(RuntimeError):produce(self.root,io.BytesIO(),os.geteuid(),os.getegid(),65536)


@unittest.skipUnless(os.geteuid()==0, "root-specific rejection")
class RootRefusal(unittest.TestCase):
    def test_root_capture_and_child_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with self.assertRaises(RuntimeError):
                capture(root,root,0,os.getegid(),[],[],guard=lambda:True,max_bytes=65536)
            with self.assertRaises(RuntimeError):
                produce(root,io.BytesIO(),0,os.getegid(),65536)

class WorkerMigration(unittest.TestCase):
    def test_exact_uid_migration_only(self):
        from install_sftp_worker import worker_uid_pair,worker_uid_plan
        template=(Path(__file__).resolve().parents[2]/'installer/templates/vps-control-sftp-worker.service').read_bytes()
        old,new=worker_uid_pair(template)
        self.assertEqual(old.replace(b'User=root\n',b'',1),new)
        self.assertEqual(worker_uid_plan(old,new),(old,new,False))
        self.assertEqual(worker_uid_plan(new,new),(old,new,True))
        with self.assertRaises(RuntimeError):worker_uid_plan(old+b'AmbientCapabilities=CAP_SYS_ADMIN\n',new)
        self.assertNotIn(b'AmbientCapabilities=',new)

if __name__=='__main__':unittest.main()
