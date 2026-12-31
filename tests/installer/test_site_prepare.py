import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'installer/debian/prepare_site_dev.py'
spec = importlib.util.spec_from_file_location('prepare_site_dev', SOURCE)
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


class SitePrepareTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.database = Path(self.temporary.name) / 'panel.sqlite3'
        with sqlite3.connect(self.database) as db:
            db.execute(f'PRAGMA application_id={prepare.bridge.APPLICATION_ID}')
            db.execute('PRAGMA user_version=5')
            db.execute('CREATE TABLE administrators (id INTEGER PRIMARY KEY)')
            db.execute('INSERT INTO administrators VALUES (1)')
            db.execute('CREATE TABLE sites (id INTEGER PRIMARY KEY, slug TEXT UNIQUE, primary_domain TEXT UNIQUE, '
                       'php_version TEXT, local_only INTEGER, state TEXT, created_by INTEGER, created_at INTEGER)')
            db.execute('CREATE TABLE site_domains (site_id INTEGER, domain TEXT UNIQUE, created_at INTEGER)')
        self.enterContext(mock.patch.object(prepare.bridge, 'DATABASE', self.database))
        self.enterContext(mock.patch.object(prepare.bridge, 'safe_database'))
        self.enterContext(mock.patch.object(prepare.os, 'geteuid', return_value=986))
        self.enterContext(mock.patch.object(prepare.pwd, 'getpwnam', return_value=mock.Mock(pw_uid=986)))

    def row(self):
        with sqlite3.connect(self.database) as db:
            return db.execute('SELECT slug,primary_domain,state FROM sites').fetchone()

    def test_seed_and_release_preserve_registration(self):
        prepare.seed()
        self.assertEqual(self.row(), ('fase4a', 'fase4a.test', 'draft'))
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE sites SET state='reserved'")
        prepare.release()
        self.assertEqual(self.row(), ('fase4a', 'fase4a.test', 'draft'))

    def test_foreign_domain_is_not_overwritten(self):
        with sqlite3.connect(self.database) as db:
            db.execute("INSERT INTO sites VALUES (1,'fase4a','other.test','8.4',1,'draft',1,1)")
        with self.assertRaisesRegex(RuntimeError, 'rascunho divergente'):
            prepare.seed()
        self.assertEqual(self.row(), ('fase4a', 'other.test', 'draft'))


if __name__ == '__main__':
    unittest.main()
