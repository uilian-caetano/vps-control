import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_backup_restore_promote import matched_scopes,DIR
from site_hosting_transaction import TransactionError
class Tests(unittest.TestCase):
    def test_exact_live_scope_match(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);a=p/"live";b=p/"candidate"
            for path in (a,b,a/"public",b/"public"):path.mkdir()
            fd=os.open(a,DIR);other=os.open(b,DIR)
            try:
                self.assertEqual(set(matched_scopes(fd,other,{"runtime":"php"})),{"public"})
                (a/"data").mkdir()
                with self.assertRaises(TransactionError):matched_scopes(fd,other,{"runtime":"php"})
                (b/"data").mkdir()
                self.assertEqual(set(matched_scopes(fd,other,{"runtime":"php"})),{"public","data"})
                (b/"app").mkdir()
                with self.assertRaises(TransactionError):matched_scopes(fd,other,{"runtime":"php"})
            finally:os.close(fd);os.close(other)
