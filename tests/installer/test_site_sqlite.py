import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import site_sqlite as db


@unittest.skipUnless(os.name=="posix","permissões Linux")
class SiteSQLiteTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.root.chmod(0o700)

    def test_create_inspect_backup_restore(self):
        db.create(self.root,"application")
        path=db.filename(self.root,"application")
        self.assertEqual(db.listing(self.root)[0]["name"],"application")
        live=db.connection(path,"rw")
        try:
            live.execute("PRAGMA journal_mode=WAL")
            live.execute('CREATE TABLE "my table" (id INTEGER, name TEXT)')
            live.execute('INSERT INTO "my table" VALUES (?,?)',(1,"test"))
            live.commit()
            db.copy_database(path,db.filename(self.root,"backup"))
            live.execute('INSERT INTO "my table" VALUES (?,?)',(2,"later"))
            live.commit()
        finally:
            live.close()
        db.copy_database(db.filename(self.root,"backup"),db.filename(self.root,"restored"))
        restored=db.connection(db.filename(self.root,"restored"))
        try:
            self.assertEqual(db.tables(restored),["my table"])
            self.assertEqual(db.rows(restored,"my table")["rows"],[[1,"test"]])
            with self.assertRaises(ValueError):
                db.rows(restored,'my table"; DROP TABLE x')
            with self.assertRaises(Exception):
                restored.execute('DELETE FROM "my table"')
        finally:
            restored.close()

    def test_refuses_paths_and_existing(self):
        for name in ("../db","/db","a/b",".env",None):
            with self.assertRaises(ValueError):
                db.filename(self.root,name)
        db.create(self.root,"original")
        with self.assertRaises(FileExistsError):
            db.create(self.root,"original")
        (self.root/"link.sqlite3").symlink_to(self.root/"original.sqlite3")
        with self.assertRaises(ValueError):
            db.connection(self.root/"link.sqlite3")
        self.assertEqual([row["name"] for row in db.listing(self.root)],["original"])


if __name__=="__main__":
    unittest.main()
