"""Fixed loopback health checks. No URL, header or proxy supplied by callers."""
from contextlib import closing, ExitStack
from pathlib import Path
import os
import socket
import sqlite3
import ssl
import stat
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
DB = Path("/var/lib/vps-control-health/health.sqlite3")
CA = Path("/etc/vps-control-panel/tls/ca.crt")
TARGETS = {"https": 18443}
HOST = "127.0.0.1"
APP_ID = 0x56505348
MINUTES = 10080


def probe(target):
    if target not in ("http", "https") or target not in TARGETS:
        raise ValueError("destino não autorizado")
    port = TARGETS[target]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("porta inválida")
    started = time.monotonic()
    expires = None

    def remaining():
        seconds = 2 - (time.monotonic() - started)
        if seconds <= 0:
            raise TimeoutError()
        return seconds

    try:
        with ExitStack() as stack:
            context = None
            if target == "https":
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                context.load_verify_locations(cafile=str(CA))
            peer = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            peer.settimeout(remaining())
            peer.connect((HOST, port))
            if context:
                peer.settimeout(remaining())
                peer = stack.enter_context(context.wrap_socket(peer, server_hostname=HOST))
                expires = int(ssl.cert_time_to_seconds(peer.getpeercert()["notAfter"]))
            peer.settimeout(remaining())
            peer.sendall(b"GET /healthz HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            response = bytearray()
            while len(response) <= 8192:
                peer.settimeout(remaining())
                chunk = peer.recv(2048)
                if not chunk:
                    break
                response.extend(chunk)
            headers, separator, body = response.partition(b"\r\n\r\n")
            status = headers.split(b"\r\n", 1)[0].split()
            if len(response) > 8192 or not separator or len(status) < 2 or status[0] not in (b"HTTP/1.0", b"HTTP/1.1"):
                outcome = "protocol"
            elif status[1] != b"200":
                outcome = "http"
            else:
                outcome = "ok" if body.strip() == b'{"status":"ok"}' else "protocol"
    except ssl.SSLCertVerificationError as error:
        outcome = "expired" if error.verify_code == 10 else "tls"
    except (FileNotFoundError, PermissionError):
        outcome = "config"
    except (ssl.SSLError, KeyError, ValueError):
        outcome = "tls"
    except TimeoutError:
        outcome = "timeout"
    except OSError:
        outcome = "offline"
    return outcome, expires, round((time.monotonic() - started) * 1000)


def save(path, now, results):
    parent = path.parent
    if parent.resolve() != parent or parent.stat().st_uid != os.geteuid() or stat.S_IMODE(parent.stat().st_mode) != 0o700:
        raise PermissionError("diretório privado obrigatório")
    try:
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    except FileExistsError:
        pass
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600):
        raise PermissionError("banco privado obrigatório")
    minute = now // 60
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE")
        identity = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if (identity, version) == (0, 0) and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            db.execute((ROOT/"database/health_v1.sql").read_text(encoding="utf8"))
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute("PRAGMA user_version=1")
        elif (identity, version) != (APP_ID, 1):
            raise ValueError("banco incompatível")
        for target in ("http", "https"):
            last = db.execute("SELECT max(minute) FROM checks WHERE target=?", (target,)).fetchone()[0]
            if last is not None and minute < last:
                raise ValueError("relógio retrocedeu")
            db.execute("DELETE FROM checks WHERE target=? AND minute<=?", (target, minute-MINUTES))
            if target in results and last != minute:
                db.execute("INSERT INTO checks VALUES (?,?,?,?,?,?)", (target, minute, now, *results[target]))


def run():
    if sys.platform != "linux" or os.geteuid() == 0 or len(sys.argv) != 1:
        sys.exit("Execute sem root e sem argumentos no Linux.")
    os.umask(0o077)
    results = {target: probe(target) for target in TARGETS}
    save(DB, int(time.time()), results)


if __name__ == "__main__":
    run()
