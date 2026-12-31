import os
import sqlite3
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

    def test_read_common_extensions_without_ambiguous_stem_or_writes(self):
        for filename,marker in (("app.sqlite3","legacy"),("app.db","db"),("app.sqlite","sqlite")):
            path=self.root/filename
            conn=sqlite3.connect(path)
            try:
                conn.execute("CREATE TABLE t(value TEXT)");conn.execute("INSERT INTO t VALUES (?)",(marker,));conn.commit()
            finally:conn.close()
            path.chmod(0o600)
        (self.root/"foreign.db").write_bytes(b"not SQLite");(self.root/"foreign.db").chmod(0o600)
        (self.root/"alias.sqlite").symlink_to(self.root/"app.sqlite")
        (self.root/"public.db").write_bytes((self.root/"app.db").read_bytes());(self.root/"public.db").chmod(0o644)
        self.assertEqual([row["name"] for row in db.listing(self.root)],["app","app.db","app.sqlite"])
        for name,marker in (("app","legacy"),("app.sqlite3","legacy"),("app.db","db"),("app.sqlite","sqlite")):
            path=db.read_filename(self.root,name);before=path.read_bytes()
            conn=db.connection(path)
            try:
                self.assertEqual(db.rows(conn,"t")["rows"],[[marker]])
                with self.assertRaises(sqlite3.OperationalError):conn.execute("DELETE FROM t")
            finally:conn.close()
            self.assertEqual(path.read_bytes(),before)
        for name in ("../app.db","app.db-wal","app.db/other","app.DB","app;drop.db","/app.sqlite"):
            with self.assertRaises(ValueError):db.read_filename(self.root,name)
        for name in ("app.db","app.sqlite","app.sqlite3"):
            with self.assertRaises(ValueError):db.filename(self.root,name)
        with self.assertRaises(ValueError):db.connection(db.read_filename(self.root,"alias.sqlite"))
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
