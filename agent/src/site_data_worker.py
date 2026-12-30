"""Bounded site-data jobs. Root validates the manifest through a fixed CLI;
each CLI drops UID/GID before accessing application files or SQLite."""
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from server import DATA_READS, JOB_ID, validate_site_data

QUEUE=Path("/var/lib/vps-control-agent-jobs")
STATE=Path("/var/lib/vps-control-site-data-worker")
TTL=900
RESULT_TTL=3600


def publish(path,value):
    state=path.parent
    with tempfile.NamedTemporaryFile(mode="w",dir=state,delete=False) as output:
        temporary=output.name
        json.dump(value,output,ensure_ascii=True)
        output.flush()
        os.fchmod(output.fileno(),0o640)
        os.fsync(output.fileno())
    os.replace(temporary,path)
    fd=os.open(state,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read_request(path,uid,validator=validate_site_data,*,ttl=TTL):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as source:
        info=os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=uid or info.st_nlink!=1
                or info.st_mode & 0o077 or info.st_size>8192 or not 0<=time.time()-info.st_mtime<=ttl):
            raise ValueError("pedido inválido")
        payload=source.read(8193)
    if len(payload)>8192:
        raise ValueError("pedido grande")
    params=json.loads(payload)
    if not validator(params):
        raise ValueError("contrato inválido")
    return params


def command(p):
    if not validate_site_data(p):
        raise ValueError("contrato inválido")
    kind,action=p["kind"],p["action"]
    script={"files":"site_files.py","sqlite":"site_sqlite.py","logs":"site_log_cli.py"}[kind]
    args=["/usr/bin/python3","-I","-B",str(ROOT/"installer/debian"/script),p["slug"],action]
    data=None
    if kind=="logs":
        args.append(p["name"])
    elif kind=="files":
        args.append(p["path"])
        for key in ("destination","sha256","mode"):
            if key in p:
                args.extend(["--"+key,p[key]])
        if "content" in p:
            data=base64.b64decode(p["content"],validate=True)
    else:
        for key in ("name","table","backup"):
            if key in p:
                args.extend(["--"+key+"="+p[key]])
        if action=="rows":
            args.extend(["--offset",str(p["offset"]),"--limit","10"])
    if action not in DATA_READS:
        args.append("--confirm")
    return args,data


def format_result(p,raw):
    action=p["action"]
    value={"status":"done"}
    if action in ("list","tables"):
        records=json.loads(raw)
        if not isinstance(records,list):
            raise ValueError("resposta inválida")
        offset=p["offset"]
        page=records[offset:offset+12]
        value["next"]=offset+len(page) if offset+len(page)<len(records) else None
        raw=json.dumps(page,ensure_ascii=False).encode()
        value["format"]="json"
    elif action=="rows":
        value["format"]="json"
        value["next"]=p["offset"]+10 if len(json.loads(raw)["rows"])==10 else None
    elif action=="download":
        if len(raw)>2048:
            return {"status":"too_large"}
        value.update(format="file",sha256=hashlib.sha256(raw).hexdigest())
    else:
        value["format"]="text"
    if len(raw)>4000:
        return {"status":"too_large"}
    value["output"]=base64.b64encode(raw).decode()
    return value


def process(path,uid):
    job=path.name.split(".")[0]
    result=STATE/(job+".json")
    if result.exists():
        # Never repeat a mutation after interruption.
        previous=json.loads(result.read_text())
        if previous.get("status")=="running":
            publish(result,{"status":"review"})
        path.unlink(missing_ok=True)
        return
    value={"status":"failed"}
    try:
        p=read_request(path,uid)
        args,data=command(p)
        publish(result,{"status":"running"})
        response=subprocess.run(args,input=data if data is not None else b"",
                                capture_output=True,timeout=30,
                                env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"})
        if response.returncode:
            value={"status":"failed" if p["action"] in DATA_READS else "review"}
        else:
            value=format_result(p,response.stdout)
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError):
        if result.exists():
            value={"status":"review"}
    publish(result,value)
    path.unlink(missing_ok=True)
    print("site data",job,value["status"],flush=True)


def main():
    if os.geteuid()!=0 or Path("/proc/1/comm").read_text().strip()!="systemd":
        raise RuntimeError("requer systemd e root")
    agent=pwd.getpwnam("vps-control-agent")
    info=STATE.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=agent.pw_gid
            or info.st_mode & 0o027):
        raise RuntimeError("estado inseguro")
    for path in STATE.glob("*.json"):
        info=path.lstat()
        if (JOB_ID.fullmatch(path.stem) and stat.S_ISREG(info.st_mode) and info.st_uid==0
                and time.time()-info.st_mtime>RESULT_TTL
                and not (QUEUE/(path.stem+".data-request")).exists()):
            path.unlink()
    if not QUEUE.exists():
        return
    info=QUEUE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=agent.pw_uid or info.st_mode & 0o077:
        raise RuntimeError("fila inválida")
    if len(list(STATE.glob("*.json")))>=100:
        return
    requests=sorted(p for p in QUEUE.glob("*.data-request") if JOB_ID.fullmatch(p.name.split(".")[0]))
    if not requests:
        return
    with open("/run/lock/vps-control-panel-dev.lock","a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        sys.path.insert(0,str(ROOT/"installer/debian"))
        from site_backup_active_request import pending
        from site_log_migration import pending as logs_pending
        if pending() or logs_pending():return
        process(requests[0],agent.pw_uid)


if __name__=="__main__":
    main()
