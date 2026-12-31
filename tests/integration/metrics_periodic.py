"""Debian smoke test with disposable storage and optional transient timer."""
import json
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collector_read_smoke import ACCOUNT, ROOT, protected_state, require, run

PYTHON = ["/usr/bin/python3", "-I", "-B"]
USER = ["/usr/sbin/runuser", "-u", ACCOUNT, "--"]
READ = """
import json, sqlite3, sys
db = sqlite3.connect('file:'+sys.argv[1]+'?mode=ro', uri=True)
rows = db.execute("SELECT sampled_at,payload FROM samples ORDER BY minute LIMIT 3")
print(json.dumps([(t,json.loads(p)['cpu_percent']) for t,p in rows]))
"""


def periodic(data, uid, direct):
    command = PYTHON + [str(ROOT / "agent/src/metrics_history.py"), str(data)]
    path = data / "metrics.sqlite3"
    unit = "vps-test-" + uuid.uuid4().hex
    if direct:
        run(*USER, *command)
    else:
        print("Aguardando duas coletas pelo timer temporário, cerca de 65 s.", flush=True)
        # Avoid sampling on opposite sides of a minute boundary due to jitter.
        if int(time.time()) % 60 >= 52:
            time.sleep(9)
        run("systemd-run", "--unit=" + unit, "--uid=" + ACCOUNT, "--collect",
            "--on-active=2s", "--on-unit-active=60s", "--timer-property=AccuracySec=1s",
            "--property=NoNewPrivileges=yes", "--property=RuntimeMaxSec=15s", *command)
    try:
        deadline = time.monotonic() + 90
        while True:
            if path.exists() and path.lstat().st_size > 0:
                info = path.lstat()
                require(info.st_uid == uid and info.st_mode & 0o777 == 0o600, "permissões do banco")
                rows = json.loads(run(*USER, *PYTHON, "-c", READ, str(path)))
                if len(rows) >= (1 if direct else 2):
                    break
            require(time.monotonic() < deadline and not direct, "coleta incompleta")
            time.sleep(2)
        require(rows[0][1] is None, "CPU inicial")
        if not direct:
            delta = rows[1][0] - rows[0][0]
            require(55 <= delta <= 65 and rows[1][1] is not None and 0 <= rows[1][1] <= 100,
                    f"intervalo ou CPU inválido {rows}")
            print(f"OK duas amostras em {delta} s, CPU {rows[1][1]}%.")
        print(f"OK SQLite privado 0600, {info.st_size} bytes.")
    finally:
        if not direct:
            run("systemctl", "stop", unit + ".timer")
            if subprocess.run(["systemctl", "is-active", "--quiet", unit + ".service"]).returncode == 0:
                run("systemctl", "stop", unit + ".service")


def interrupt(*_):
    raise SystemExit(1)


if __name__ == "__main__":
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    user = pwd.getpwnam(ACCOUNT)
    require(user.pw_uid > 0, "conta inválida")
    before = protected_state()
    with tempfile.TemporaryDirectory(dir="/run", prefix="vps-history-") as folder:
        data = Path(folder)
        os.chown(data, user.pw_uid, user.pw_gid)
        periodic(data, user.pw_uid, sys.argv[1:] == ["--direct"])
    require(not data.exists() and before == protected_state(), "estado divergente")
    print("RESULTADO: histórico validado, banco temporário removido e configurações e serviços preservados.")
