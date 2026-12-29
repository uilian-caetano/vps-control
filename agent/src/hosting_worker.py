"""Run one bounded hosting request using only fixed, root-owned CLIs."""
import fcntl
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from server import HOSTING_RESULTS, COMPONENT_QUEUE, JOB_ID, validate_hosting
from site_data_worker import publish, read_request

STATE = HOSTING_RESULTS
QUEUE = COMPONENT_QUEUE
LOCK = Path("/run/lock/vps-control-panel-dev.lock")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"}


def command(params):
    if not validate_hosting(params) or params["action"]=="publish":
        raise ValueError("invalid single-stage hosting request")
    base = ROOT / "installer/debian"
    slug = params["slug"]
    if params["action"] == "reserve":
        return ["/usr/bin/python3", "-I", "-B", str(base/"bind_site_inventory.py"), "reserve", slug]
    if params["action"] == "dns-configure":
        return ["/usr/bin/python3", "-I", "-B", str(base/"site_cloudflare_admin.py"), "configure-envelope", "--confirm"]
    if params["action"] == "dns-create":
        return ["/usr/bin/python3", "-I", "-B", str(base/"site_cloudflare_admin.py"), "create", slug, "--confirm"]
    if params["action"] == "tls-enable":
        return ["/usr/bin/python3", "-I", "-B", str(base/"activate_hosting_tls.py"), slug, "--confirm"]
    return ["/usr/bin/python3", "-I", "-B", str(base/"activate_hosting_site.py"), "activate", slug, "--confirm"]


def execute(params):
    args = command(params)
    lock = None
    try:
        # The activation adapter acquires this maintenance lock independently.
        # Reserve must serialize with panel upgrades as well.
        if params["action"] == "reserve":
            lock = os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            info = os.fstat(lock)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                    or info.st_nlink != 1 or info.st_mode & 0o022):
                raise RuntimeError("unsafe maintenance lock")
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Ciphertext only is written to stdin; credentials never enter argv,
        # stdout, stderr, request logs or the unprivileged queue in plaintext.
        input_options = ({"input":json.dumps(params,separators=(",",":")).encode("ascii")}
                         if params["action"]=="dns-configure" else {"stdin":subprocess.DEVNULL})
        subprocess.run(args, **input_options, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=180, env=ENV)
    finally:
        if lock is not None:
            os.close(lock)


PUBLICATION_STAGES={"reserve","dns","http","ssl","complete"}


def publication_command(params,job,*,continuation=False):
    if not validate_hosting(params) or params["action"]!="publish" or not JOB_ID.fullmatch(job):
        raise ValueError("invalid publication request")
    args=["/usr/bin/python3","-I","-B",str(ROOT/"installer/debian/site_publication_runner.py"),
          params["slug"],params["fingerprint"],job,"--confirm"]
    if params["retry"] and not continuation:args.append("--retry")
    return args


def run_publication(params,job,*,continuation=False):
    result=subprocess.run(publication_command(params,job,continuation=continuation),
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          check=True,timeout=180,env=ENV)
    if len(result.stdout)>8192:raise ValueError("oversized publication result")
    value=json.loads(result.stdout.splitlines()[-1]) if result.stdout.strip() else None
    if (not isinstance(value,dict) or set(value)!={"status","stage"}
            or value["status"] not in {"pending","failed","review","done"}
            or value["stage"] not in PUBLICATION_STAGES
            or (value["stage"]=="complete")!=(value["status"]=="done")):
        raise ValueError("invalid publication result")
    return value


def continuation_value(params,stage):
    return {"status":"running","stage":stage,"continuation":True,"slug":params["slug"],
            "fingerprint":params["fingerprint"],"retry":params["retry"]}


def read_result(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as source:
        info=os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_gid!=os.getegid()
                or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o640 or not 0<info.st_size<=4096):
            raise ValueError("unsafe hosting result")
        value=json.load(source)
        if not isinstance(value,dict):raise ValueError("invalid hosting result")
        return value


def process(path, uid):
    job = path.name.removesuffix(".hosting-request")
    if not JOB_ID.fullmatch(job):raise ValueError("invalid job id")
    result=STATE/(job+".json")
    value={"status":"failed"};params=None;continuation=False
    try:
        if os.path.lexists(result):
            previous=read_result(result)
            if previous.get("status")!="running":
                path.unlink(missing_ok=True);return
            if previous.get("continuation") is not True:
                publish(result,{"status":"review"});path.unlink(missing_ok=True);return
            params=read_request(path,uid,validate_hosting)
            stage=previous.get("stage")
            if params["action"]!="publish" or stage not in PUBLICATION_STAGES-{"complete"} or previous!=continuation_value(params,stage):
                raise ValueError("publication continuation mismatch")
            continuation=True
        else:params=read_request(path,uid,validate_hosting)
        # Clear the continuation marker BEFORE each mutation. A crash cannot
        # cause the worker to repeat an unknown side effect.
        publish(result,{"status":"running"})
        if params["action"]=="publish":
            value=run_publication(params,job,continuation=continuation)
            if value["status"]=="pending":
                publish(result,continuation_value(params,value["stage"]))
                print("hosting job",job,"pending",value["stage"],flush=True)
                return  # same validated queue request continues on next timer
        else:
            execute(params);value={"status":"done"}
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        if os.path.lexists(result):value={"status":"review"}
        print("hosting job",job,type(exc).__name__,flush=True)
    publish(result,value);path.unlink(missing_ok=True)
    print("hosting job",job,value["status"],flush=True)


def main():
    if os.geteuid() != 0 or Path("/proc/1/comm").read_text().strip() != "systemd":
        raise RuntimeError("requires root and systemd")
    agent = pwd.getpwnam("vps-control-agent")
    info = STATE.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_gid != agent.pw_gid
            or info.st_mode & 0o027):
        raise RuntimeError("unsafe holding directory")
    if not QUEUE.exists():
        return
    info = QUEUE.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != agent.pw_uid or info.st_mode & 0o077):
        raise RuntimeError("unsafe queue")
    # Preserve review evidence; only expire completed/refused jobs.
    for path in STATE.glob("*.json"):
        info = path.lstat()
        if (JOB_ID.fullmatch(path.stem) and stat.S_ISREG(info.st_mode) and info.st_uid == 0
                and time.time()-info.st_mtime > 86400
                and not (QUEUE/(path.stem+".hosting-request")).exists()
                and json.loads(path.read_text()).get("status") in ("done", "failed")):
            path.unlink()
    if len(list(STATE.glob("*.json"))) >= 100:
        return
    jobs = sorted(p for p in QUEUE.glob("*.hosting-request")
                  if JOB_ID.fullmatch(p.name.removesuffix(".hosting-request")))
    if jobs:
        process(jobs[0], agent.pw_uid)


if __name__ == "__main__":
    main()
