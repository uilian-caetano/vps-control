import io,os,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_stream_worker import gate,produce
from site_backup_manifest import verify_archive
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_isolated_entrypoint_fails_closed_without_import_error(self):
        path=Path(__file__).resolve().parents[2]/"installer/debian/site_backup_stream_worker.py"
        result=subprocess.run([sys.executable,"-I","-B",str(path)],capture_output=True,timeout=5)
        self.assertEqual((result.returncode,result.stdout,result.stderr),(1,b"",b"Captura de backup recusada.\n"))
    def test_gate_closure_cancels(self):
        read,write=os.pipe()
        try:
            os.write(write,b'1');guard=gate(read);self.assertTrue(guard())
            os.close(write);write=None;self.assertFalse(guard())
        finally:
            os.close(read)
            if write is not None:os.close(write)
    @unittest.skipIf(os.geteuid()==0,'nonroot fixture required')
    def test_produce_and_verify(self):
        with tempfile.TemporaryDirectory() as name:
            tmp=Path(name);source=tmp/'source';stage=tmp/'stage'
            source.mkdir(mode=0o700);stage.mkdir(mode=0o700);(source/'public').mkdir(mode=0o700)
            (source/'public'/'index.php').write_bytes(b'fixture')
            identity={'slug':'worker','domain':'worker.test','site_id':1,'created_at':1,'uid':os.geteuid(),'runtime':'php'}
            stream=io.BytesIO();proof=produce(source,stage,stream,identity,guard=lambda:True,max_bytes=1024)
            stream.seek(0);self.assertEqual(verify_archive(stream,identity),proof)
            self.assertEqual((source/'public'/'index.php').read_bytes(),b'fixture')
if __name__=='__main__':unittest.main()
