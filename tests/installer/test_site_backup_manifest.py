import hashlib,io,json,sqlite3,stat,sys,tempfile,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_manifest import manifest,site_identity,verify_archive
from site_specs import SiteSpec
from site_hosting_transaction import TransactionError

class Tests(unittest.TestCase):
    identity=site_identity(SiteSpec('demo','demo.test',local=True),1,100,1234,runtime='php')
    body=b'fixture'
    def record(self,path='public/index.php',kind='file',body=None):
        body=self.body if body is None else body
        return {'path':path,'size':len(body),'sha256':hashlib.sha256(body).hexdigest(),'kind':kind}
    def archive(self,rows,*,alter=None,extra=None,directories=None,payloads=None):
        value=manifest(self.identity,rows,directories=directories)
        dest=io.BytesIO()
        with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED) as z:
            def write(name,data,mode=stat.S_IFREG|0o600):
                info=zipfile.ZipInfo(name);info.create_system=3;info.external_attr=mode<<16
                z.writestr(info,data)
            write('manifest.json',json.dumps(value))
            for row in rows:write(row['path'],alter if alter is not None else (payloads or {}).get(row['path'],self.body))
            if extra:write(*extra)
        dest.seek(0);return dest
    def sqlite_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'fixture.sqlite3'
            db=sqlite3.connect(path)
            try:
                db.execute('CREATE TABLE fixture(x)');db.execute('INSERT INTO fixture VALUES(42)');db.commit()
            finally:db.close()
            return path.read_bytes()
    def test_verified_scope_and_identity(self):
        payload=self.sqlite_bytes();name='data/sample.sqlite3'
        rows=[self.record(name,'sqlite-copy',payload),self.record()]
        self.assertEqual(verify_archive(self.archive(rows,payloads={name:payload}),self.identity),{'files':2,'total_bytes':len(payload)+7})
        with self.assertRaises(TransactionError):verify_archive(self.archive(rows,payloads={name:payload}),{**self.identity,'uid':4321})
    def test_legacy_ordinary_db_and_new_sqlite_copy_read(self):
        payload=self.sqlite_bytes()
        for suffix in ('db','sqlite'):
            name='data/sample.'+suffix
            ordinary=[self.record(name),self.record()]
            self.assertEqual(verify_archive(self.archive(ordinary),self.identity),{'files':2,'total_bytes':14})
            rows=[self.record(name,'sqlite-copy',payload),self.record()]
            self.assertEqual(verify_archive(self.archive(rows,payloads={name:payload},directories=['data','public']),self.identity),
                             {'files':2,'total_bytes':len(payload)+7})
            with self.assertRaises(TransactionError):
                verify_archive(self.archive([self.record(name,'file',payload)],payloads={name:payload}),self.identity)
            with self.assertRaises(TransactionError):
                verify_archive(self.archive([self.record(name,'sqlite-copy')]),self.identity)
            with self.assertRaises(TransactionError):
                manifest(self.identity,[self.record('public/sample.'+suffix,'sqlite-copy',payload)])
            with self.assertRaises(TransactionError):
                verify_archive(self.archive([self.record('public/sample.'+suffix,'file',payload)],payloads={'public/sample.'+suffix:payload}),self.identity)
        with self.assertRaises(TransactionError):
            verify_archive(self.archive([self.record('data/sample.unknown','file',payload)],payloads={'data/sample.unknown':payload}),self.identity)
    def test_refuse_path_or_live_db(self):
        for name in ('../secret','data/../secret','public//bad','/public/file','data/x.sqlite3-wal','app/main.py','data/test.sqlite3'):
            with self.assertRaises(TransactionError):manifest(self.identity,[self.record(name)])
        with self.assertRaises(TransactionError):manifest(self.identity,[self.record('public/a'),self.record('public/a/b')])
    def test_refuse_appended_data_and_multidisk(self):
        original=self.archive([self.record()]).getvalue()
        with self.assertRaises(TransactionError):verify_archive(io.BytesIO(original+b'x'),self.identity)
        broken=bytearray(original);broken[-18]=1
        with self.assertRaises(TransactionError):verify_archive(io.BytesIO(broken),self.identity)
    def test_v2_empty_dirs_and_explicit_parent_proof(self):
        dirs=['public','public/empty','public/empty/nested']
        self.assertEqual(verify_archive(self.archive([],directories=dirs),self.identity),{'files':0,'total_bytes':0})
        for invalid in (['public/empty'],['public','public/empty/nested'],['public','public'],
                        ['public','public/../outside'],['app','public'],['public','public/index.php']):
            with self.assertRaises(TransactionError):manifest(self.identity,[self.record()],directories=invalid)
        self.assertEqual(manifest(self.identity,[self.record()],directories=['public'])['version'],2)
        self.assertEqual(manifest(self.identity,[self.record()])['version'],1)
    def test_archive_must_match_hash_and_exact_entries(self):
        rows=[self.record()]
        with self.assertRaises(TransactionError):verify_archive(self.archive(rows,alter=b'changed'),self.identity)
        with self.assertRaises(TransactionError):verify_archive(self.archive(rows,extra=('public/extra',b'file')),self.identity)
        with self.assertRaises(TransactionError):verify_archive(self.archive(rows,extra=('data/link',b'target',stat.S_IFLNK|0o777)),self.identity)
if __name__=='__main__':unittest.main()
