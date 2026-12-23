"""Read the disposable seven-day history through real authenticated HTTPS requests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import time

from panel_auth_lite import (children, collect_window, enroll_accounts, password_flow,
                             submit_totp, report_latency)
from panel_base_smoke import ROOT, fixture_code, get_cookie, https_request, require

WINDOWS = {"1h": 60, "24h": 144, "7d": 168}


def populate(path):
    def capacity(total, used):
        return {"total_bytes": total, "used_bytes": used, "available_bytes": total-used}

    def rows():
        end = int(time.time()) // 60
        for minute in range(end-10079, end+1):
            stamp = minute * 60
            sample = {
                "version": 1, "sampled_at": stamp, "uptime_seconds": stamp,
                "cpu_percent": minute % 70, "load_average": [0.1, 0.2, 0.3],
                "cpu_baseline": {"boot_id": "0"*36, "ticks": [stamp]*8},
                "memory": capacity(1024**3, 330*1024**2), "swap": capacity(1024**3, 0),
                "root_filesystem": dict(capacity(40*1024**3, 2*1024**3),
                                        inodes={"total": 2500000, "free": 2400000}),
            }
            yield minute, stamp, json.dumps(sample, separators=(",", ":"))

    owner = path.parent.stat()
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        db.execute((ROOT/"database/metrics_v1.sql").read_text())
        db.execute("PRAGMA application_id=0x5650534D")
        db.execute("PRAGMA user_version=1")
        db.executemany("INSERT INTO samples VALUES (?,?,?)", rows())
        db.commit()
        require(db.execute("SELECT count(*) FROM samples").fetchone() == (10080,), "histórico incompleto")
    os.chown(path, owner.st_uid, owner.st_gid)
    print(f"Histórico sintético: 10080 amostras, {path.stat().st_size} bytes.", flush=True)


def measure(port, tls, username, password, database, nginx, fpm):
    directory = database.parents[1]
    require(directory.parent == Path("/run") and directory.name.startswith("vps-panel-base-"),
            "ensaio exige diretório descartável")
    populate(directory/"metrics/metrics.sqlite3")
    tokens = []
    source = "127.0.0.1"
    for user, seed in enroll_accounts(port, tls, username, password, database, 2):
        (status, _, headers), _ = password_flow(port, tls, user, password, source)
        require(status == 303, "falha na senha sintética")
        status, _, headers = submit_totp(port, tls, headers,
                                        lambda _: fixture_code(seed, int(time.time())//30), source)
        require(status == 303 and headers.get("location") == "/admin", "falha no TOTP sintético")
        tokens.append(get_cookie(headers).value)

    def expiry():
        with closing(sqlite3.connect(database)) as db:
            return [db.execute("SELECT expires_at FROM administrator_sessions WHERE token_hash=?",
                               (hashlib.sha256(t.encode()).hexdigest(),)).fetchone() for t in tokens]

    def request(token, window):
        started = time.monotonic()
        status, page, headers = https_request(port, tls, "/admin?refresh=1&range="+window, token=token)
        elapsed = 1000*(time.monotonic()-started)
        count = page.count("<circle")
        require(status == 200 and headers.get("x-dashboard") == "metrics" and page.count("<svg") == 4
                and "HTTPS local" in page and "Recuperado em" in page
                and 4*(WINDOWS[window]-3) <= count <= 4*WINDOWS[window], "resposta inválida em "+window)
        return window, elapsed

    def load(start):
        results = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for i in range(12):
                time.sleep(max(0, start+2*i-time.monotonic()))
                tasks = [pool.submit(request, token, list(WINDOWS)[i%3]) for token in tokens]
                results.extend(task.result() for task in tasks)
        return results

    before = expiry()
    require(all(before), "sessões de teste ausentes")
    deadline = time.monotonic()+18
    while children(fpm):
        require(time.monotonic() < deadline, "pool não entrou em repouso")
        time.sleep(0.2)
    print("Iniciando repouso de 30 s e carga de 30 s com dois clientes.", flush=True)
    collect_window("REPOUSO", 30, nginx, fpm)
    results = collect_window("DASHBOARD", 30, nginx, fpm, load)
    require(before == expiry(), "consulta automática prolongou a sessão")
    for window in WINDOWS:
        report_latency(window, [ms for w, ms in results if w == window])
    print("OK 24 respostas HTTPS com quatro gráficos, limites de pontos e prazos de sessão preservados.")
