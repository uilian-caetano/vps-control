from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from metrics_history import history, record


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "metrics.sqlite3"

    def write(self, minute, extra=""):
        return record(self.root, lambda previous: {
            "sampled_at": minute * 60, "cpu_baseline": {"ticks": [minute]},
            "cpu_percent": 25 if previous else None, "extra": extra})

    def test_retention_and_ranges(self):
        self.write(0)
        with closing(sqlite3.connect(self.path)) as db:
            db.executemany("INSERT INTO samples VALUES (?,?,?)",
                           ((m, m*60, '{"sampled_at":%d}' % (m*60)) for m in range(1, 10080)))
            db.commit()
            self.write(10080)
            self.assertEqual(db.execute("SELECT min(minute),max(minute),count(*) FROM samples").fetchone(),
                             (1, 10080, 10080))
            for window, count in (("1h", 60), ("24h", 1440), ("7d", 10080)):
                rows = list(history(db, 604800, window))
                self.assertEqual(len(rows), count)
                self.assertEqual(rows[0]["sampled_at"], (10081-count)*60)
                self.assertNotIn("cpu_baseline", rows[-1])
            self.assertFalse(list(history(db, 1209600, "7d")))

    def test_concurrent_writers(self):
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(self.write, [1]*8)), 1)

    def test_gap_and_clock(self):
        for minute in (1, 2, 4):
            self.write(minute)
        with self.assertRaises(ValueError):
            self.write(3)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual([r["cpu_percent"] for r in history(db, 240, "1h")], [None, 25, None])

    def test_failed_insert_rolls_back_prune(self):
        self.write(1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.write(10081, "x"*8193)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT minute FROM samples").fetchall(), [(1,)])

    def test_foreign_database(self):
        self.path.touch(mode=0o600)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE unrelated(id INTEGER)")
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.write(1)
        self.assertEqual(before, self.path.read_bytes())

    @unittest.skipUnless(os.name == "posix", "Unix permissions")
    def test_private_permissions(self):
        self.path.symlink_to(self.root / "missing")
        with self.assertRaises(ValueError):
            self.write(1)
        self.path.unlink()
        self.write(1)
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):
            self.write(2)
        self.root.chmod(0o755)
        with self.assertRaises(PermissionError):
            self.write(3)
