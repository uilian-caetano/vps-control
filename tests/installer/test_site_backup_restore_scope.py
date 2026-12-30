import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_restore_scope import exchange,directory_identity
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_actual_exchange_and_inverse(self):
        with tempfile.TemporaryDirectory() as d:
            live=Path(d)/"site";candidate=live/".restore";live.mkdir();candidate.mkdir(mode=0o700)
            for p,value in ((live/"public","original"),(candidate/"public","restored")):
                p.mkdir();(p/"index.php").write_text(value)
            a=os.open(live,os.O_RDONLY|os.O_DIRECTORY);b=os.open(candidate,os.O_RDONLY|os.O_DIRECTORY)
            try:
                pair={"original":directory_identity(a,"public"),"candidate":directory_identity(b,"public")}
                with self.assertRaises(TransactionError):exchange(a,b,"public",{"original":[1,2],"candidate":pair["candidate"]})
                self.assertTrue(exchange(a,b,"public",pair))
                self.assertEqual((live/"public/index.php").read_text(),"restored")
                self.assertEqual((candidate/"public/index.php").read_text(),"original")
                self.assertTrue(exchange(a,b,"public",{"original":pair["candidate"],"candidate":pair["original"]}))
                self.assertEqual((live/"public/index.php").read_text(),"original")
            finally:os.close(a);os.close(b)
    def test_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"external").mkdir();(p/"public").symlink_to(p/"external")
            fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
            try:
                with self.assertRaises(TransactionError):directory_identity(fd,"public")
            finally:os.close(fd)
if __name__=="__main__":unittest.main()
