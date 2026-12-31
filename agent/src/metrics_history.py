"""One local sample per UTC minute in a dedicated private SQLite file."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from collect_metrics import collect

SCHEMA = HERE.parents[1] / "database/metrics_v1.sql"
APP_ID = 0x5650534D
WINDOWS = {"1h": 60, "24h": 1440, "7d": 10080}


def private_file(directory):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid directory")
    path = directory / "metrics.sqlite3"
    if os.name == "posix":
        info = directory.stat()
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("private directory required")
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        pass
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("invalid metrics file")
    if os.name == "posix" and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
        raise PermissionError("private database required")
    return path


def record(directory, source=collect):
    path = private_file(directory)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE")
        identity = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if (identity, version) == (0, 0) and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            db.execute(SCHEMA.read_text(encoding="utf-8"))
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute("PRAGMA user_version=1")
        elif (identity, version) != (APP_ID, 1):
            raise ValueError("unrecognized database")
        last = db.execute("SELECT minute,payload FROM samples ORDER BY minute DESC LIMIT 1").fetchone()
        sample = source(json.loads(last[1]).get("cpu_baseline") if last else None)
        stamp = sample["sampled_at"]
        minute = stamp // 60
        if last and minute < last[0]:
            raise ValueError("clock moved backwards")
        if last and minute == last[0]:
            return False
        if not last or minute != last[0] + 1:
            sample["cpu_percent"] = None
        db.execute("DELETE FROM samples WHERE minute <= ?", (minute - WINDOWS["7d"],))
        db.execute("INSERT INTO samples VALUES (?,?,?)",
                   (minute, stamp, json.dumps(sample, allow_nan=False, separators=(",", ":"))))
        return True


def history(db, now, window):
    """Return chronological samples, leaving missing minutes empty."""
    count = WINDOWS[window]
    end = now // 60
    rows = db.execute("SELECT payload FROM samples WHERE minute BETWEEN ? AND ? "
                      "AND sampled_at <= ? ORDER BY minute LIMIT ?", (end-count+1, end, now, count))
    for payload, in rows:
        sample = json.loads(payload)
        sample.pop("cpu_baseline", None)
        yield sample


if __name__ == "__main__":
    if sys.platform != "linux" or os.geteuid() == 0 or len(sys.argv) != 2:
        sys.exit("Use Linux sem root e informe o diretório privado.")
    os.umask(0o077)
    print("gravada" if record(sys.argv[1]) else "minuto já registrado")
