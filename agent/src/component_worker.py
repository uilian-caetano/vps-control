"""Root worker for a fixed Python runtime package. No arbitrary commands.
APT failures require operator review; never automatically remove packages.
"""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer/debian"))
from prepare_host import APT, ENV, changes, require, run

QUEUE = Path("/var/lib/vps-control-agent-jobs")
STATE = Path("/var/lib/vps-control-component-worker")
POLICY = Path("/usr/sbin/policy-rc.d")
PACKAGE = "python3-venv"
JOB = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
TTL = 900


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(path, status):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        name = out.name
        json.dump({"status": status}, out)
        out.flush()
        os.fchmod(out.fileno(), 0o644)
        os.fsync(out.fileno())
    os.replace(name, path)
    sync_dir(path.parent)


def read_request(path, uid):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd) as source:
        info = os.fstat(source.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == uid and info.st_nlink == 1
                and not info.st_mode & 0o077 and info.st_size == 6, "pedido inválido")
        require(0 <= time.time() - info.st_mtime <= TTL, "pedido expirado")
        require(source.read(7) == "python", "componente indisponível")


def capacity():
    code = 'require $argv[1]; $p=\\VpsControl\\Capacity::additions(\\VpsControl\\Capacity::inventory(),["python"]); exit($p["bloqueios"]?1:0);'
    subprocess.run(["/usr/bin/php8.4", "-r", code, str(ROOT / "src/app/Capacity.php")],
                   check=True, timeout=15, env=ENV)


def installed():
    result = subprocess.run(["/usr/bin/dpkg-query", "-W", "-f=$"+"{db:Status-Status}", PACKAGE],
                            text=True, capture_output=True, timeout=10, env=ENV)
    return result.returncode == 0 and result.stdout.strip() == "installed"


def plan():
    require(not run("/usr/bin/dpkg", "--audit").strip(), "dpkg requer revisão")
    planned = changes(run(*APT, "-s", "install", PACKAGE))
    require(PACKAGE in {name.split(":")[0] for name, _ in planned}, "plano divergente")
    return planned


def prepare(logdir):
    if installed():
        return
    capacity()
    require(not os.path.lexists(POLICY), "policy-rc.d existente")
    planned = plan()
    (logdir / "plan.json").write_text(json.dumps(planned))
    args = [name + "=" + version for name, version in planned]
    require(changes(run(*APT, "-s", "install", *args)) == planned, "plano APT alterado")
    capacity()
    policy = b"#!/bin/sh\nexit 101\n"
    fd = os.open(POLICY, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o755)
    identity = os.fstat(fd)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(policy)
            out.flush()
            os.fchmod(out.fileno(), 0o755)
        with (logdir / "apt.log").open("x") as log:
            subprocess.run([*APT, "-y", "install", *args], check=True, timeout=180,
                           env=ENV, stdout=log, stderr=subprocess.STDOUT)
        require(installed(), "pacote ausente")
        require(not run("/usr/bin/dpkg", "--audit").strip(), "dpkg requer revisão")
    finally:
        info = POLICY.lstat()
        require((info.st_dev, info.st_ino) == (identity.st_dev, identity.st_ino)
                and stat.S_ISREG(info.st_mode) and POLICY.read_bytes() == policy, "política alterada")
        POLICY.unlink()


def process(path, uid):
    job = path.name.split(".")[0]
    result = STATE / (job + ".json")
    blocked = STATE / "needs-review"
    status = "refused"
    if result.exists():
        previous = json.loads(result.read_text()).get("status")
        status = "review" if previous == "running" else previous
    else:
        try:
            read_request(path, uid)
            if blocked.exists():
                status = "review"
                raise RuntimeError("instalação anterior requer revisão")
            capacity()
            # Bound retained jobs. Never overwrite or delete diagnostic evidence.
            require(len(list(STATE.glob("*.json"))) < 100, "retenção requer revisão")
            logdir = STATE / (job + ".private")
            logdir.mkdir(mode=0o700)
            with blocked.open("x") as marker:
                marker.write(job)
                marker.flush()
                os.fsync(marker.fileno())
            sync_dir(STATE)
            publish(result, "running")
            status = "review"
            prepare(logdir)
            publish(result, "prepared")
            blocked.unlink()
            sync_dir(STATE)
            status = "prepared"
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            print("component prepare", job, type(exc).__name__, flush=True)
    publish(result, status)
    path.unlink(missing_ok=True)
    print("component prepare", job, status, flush=True)


def main():
    require(os.geteuid() == 0, "worker requer root")
    require(Path("/proc/1/comm").read_text().strip() == "systemd", "systemd necessário")
    uid = pwd.getpwnam("vps-control-agent").pw_uid
    if not QUEUE.exists():
        return
    q = QUEUE.lstat()
    require(stat.S_ISDIR(q.st_mode) and q.st_uid == uid and not q.st_mode & 0o077, "fila inválida")
    info = STATE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022, "estado inválido")
    requests = sorted(p for p in QUEUE.glob("*.component-request") if JOB.fullmatch(p.name.split(".")[0]))
    if not requests:
        return
    with contextlib.ExitStack() as stack:
        for name in ("/run/vps-control-install.lock", "/run/lock/vps-control-panel-dev.lock"):
            lock = stack.enter_context(open(name, "a"))
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
        process(requests[0], uid)


if __name__ == "__main__":
    main()
