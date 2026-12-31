"""Local VPS Control agent for a systemd-activated Linux Unix socket."""

import json
import hashlib
import base64
import binascii
from pathlib import Path
import re
import logging
import os
import socket
import struct
import stat
import tempfile
from threading import Lock
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from uuid import UUID

VERSION = 1
MAX_MESSAGE = 8192
DEADLINE_SECONDS = 2.0
MAX_CONNECTIONS = 4
SOCKET_PATH = "/run/vps-control/agent.sock"
PANEL_USER = "vps-control-panel"
CREDENTIALS = struct.Struct("@iII")
FIELDS = {"version", "request_id", "operation", "params"}
LOG = logging.getLogger("vps-control-agent")


def unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def invalid_constant(_value):
    raise ValueError("invalid JSON number")


def request_id_from(request):
    value = request.get("request_id")
    if not isinstance(value, str) or len(value) != 36:
        return None
    try:
        return value if str(UUID(value)) == value else None
    except ValueError:
        return None


COMPONENTS = {
    "nginx": ("nginx", "vps-control-panel-web.service"),
    "php-fpm": ("php8.4-fpm", "vps-control-panel-fpm.service"),
    "sqlite": ("php8.4-sqlite3", None),
    "python": ("python3-venv", None),
    "sftp-password": ("libpam-pwdfile", None),
    "mariadb": ("mariadb-server", "mariadb.service"),
    "mysql": ("mysql-server", "mysql.service"),
    "redis": ("redis-server", "redis-server.service"),
    "email": ("postfix", "postfix.service"),
    "certbot": ("certbot", "certbot.timer"),
}


def component_inventory():
    result = {name: "unknown" for name in COMPONENTS}
    try:
        query = subprocess.run(
            ["/usr/bin/dpkg-query", "-W", "-f=$"+"{Package} "+"$"+"{db:Status-Status}\\n",
             *(package for package, _ in COMPONENTS.values()), "gunicorn", "uvicorn"],
            text=True, capture_output=True, timeout=0.5, env={"LC_ALL": "C"})
        if query.returncode not in (0, 1):
            return result
        installed = {line.split()[0] for line in query.stdout.splitlines() if line.endswith(" installed")}
        if not installed:
            return result
        for name, (package, _) in COMPONENTS.items():
            if name=="python":
                runtime={"python3-venv","gunicorn","uvicorn"}
                result[name]="installed" if runtime<=installed else "unknown" if installed&runtime else "absent"
            else:
                result[name] = "installed" if package in installed else "absent"
        units = {unit: name for name, (_, unit) in COMPONENTS.items() if unit and result[name] == "installed"}
        if units:
            status = subprocess.run(["/usr/bin/systemctl", "show", "--no-pager",
                                     "-p", "Id", "-p", "ActiveState", "-p", "LoadState", *units],
                                    text=True, capture_output=True, timeout=0.6, env={"LC_ALL": "C"})
            for block in status.stdout.split("\n\n"):
                fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
                name = units.get(fields.get("Id"))
                state = fields.get("ActiveState")
                if name and fields.get("LoadState") == "masked":
                    result[name] = "masked"
                elif name and fields.get("LoadState") == "loaded" and state in ("active", "inactive", "failed"):
                    result[name] = state
    except (OSError, subprocess.TimeoutExpired):
        pass
    return result


def external_sftp_busy():
    # The agent is unprivileged; only existence of these root-controlled
    # directories is visible. Unknown/interrupted state blocks mutation.
    return os.path.lexists("/run/vps-control-sftp-external-control") or os.path.lexists("/run/vps-control-sftp-external")


def queue_python(frame, request_id):
    request=json.loads(frame)
    slug=request["params"]["slug"]
    queue=Path("/var/lib/vps-control-agent-jobs")
    with COMPONENT_LOCK:
        if external_sftp_busy() or os.path.lexists(QA_RESULTS/"auto-running") or any(queue.glob("*.qa-request")) or any(queue.glob("*.sftp-request")) or len(list(queue.glob("*.request")))>=10:
            raise OSError("fila cheia ou atualizacao pendente")
        with (queue/(request_id+".request")).open("x") as output:
            output.write(slug)
    return {"status":"queued","request_id":request_id}


def python_status(frame):
    request=json.loads(frame)
    job=request["params"]["id"]
    queue=Path("/var/lib/vps-control-agent-jobs")
    try:
        fd=os.open(queue/(job+".result"),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd) as result:
            value=result.read(20)
        return {"status":value if value in ("active","failed") else "unknown"}
    except FileNotFoundError:
        return {"status":"queued" if (queue/(job+".request")).exists() else "unknown"}


COMPONENT_QUEUE = Path("/var/lib/vps-control-agent-jobs")
COMPONENT_RESULTS = Path("/var/lib/vps-control-component-worker")
COMPONENT_LOCK = Lock()
JOB_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


COMPONENT_ALLOWED = ("python", "mariadb", "redis", "certbot")
DEPENDENCY_ALLOWED = ("python", "sftp-password")
DEPENDENCY_REASONS={"request","queue","window","capacity","packages","plan","stale-plan","prior-review",
                    "release","ssh","services","pam","schema","sftp-preflight","python-preflight","apply",
                    "sftp-smoke","python-smoke","retention","unknown","apt-command","apt-origin","apt-runtime","apt-scope","apt-format","apt-recheck"}


def dependency_summary(value,component,now):
    if not isinstance(value,dict) or set(value)!={"component","action","job","status","reason","checked_at"} or value["component"]!=component:
        return None
    action=value["action"];status=value["status"];reason=value["reason"]
    if (not isinstance(value["job"],str) or not JOB_ID.fullmatch(value["job"])
            or action not in ("plan","apply","sftp-smoke","python-smoke")
            or (action=="sftp-smoke" and component!="sftp-password")
            or (action=="python-smoke" and component!="python")
            or status not in ("running","plan","prepared","sftp-ready","python-ready","refused","review")
            or (status=="plan" and action!="plan")
            or (status=="prepared" and action!="apply")
            or (status=="sftp-ready" and action!="sftp-smoke")
            or (status=="python-ready" and action!="python-smoke")
            or (reason is not None and (not isinstance(reason,str) or reason not in DEPENDENCY_REASONS))
            or (status in {"refused","review"} and reason is None)
            or (status not in {"refused","review"} and reason is not None)
            or type(value["checked_at"]) is not int or not 0<value["checked_at"]<=now+300):
        return None
    return value


REVIEW_FAILURES={"stale-plan","queue","window","qa-state","unknown"}


def review_attempt(value,now):
    if not isinstance(value,dict) or set(value)!={"job","status","reason","checked_at"}:return None
    if (not isinstance(value["job"],str) or not JOB_ID.fullmatch(value["job"])
            or value["status"] not in ("review-cleared","review-refused")
            or (value["status"]=="review-cleared" and value["reason"] is not None)
            or (value["status"]=="review-refused" and (not isinstance(value["reason"],str) or value["reason"] not in REVIEW_FAILURES))
            or type(value["checked_at"]) is not int or not 0<value["checked_at"]<=now+300):return None
    return value


def dependencies_overview():
    """Read only root-owned summaries, package gate projections and queue age."""
    now=int(time.time());last={};pending=None;review_last=None
    try:
        info=COMPONENT_RESULTS.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022:return {"available":False}
        blocked=os.path.lexists(COMPONENT_RESULTS/"needs-review")
        directory=COMPONENT_RESULTS/"dependency-status"
        if os.path.lexists(directory):
            info=directory.lstat()
            if stat.S_ISDIR(info.st_mode) and info.st_uid==0 and stat.S_IMODE(info.st_mode)==0o755:
                for component in DEPENDENCY_ALLOWED:
                    try:
                        fd=os.open(directory/(component+".json"),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                        with os.fdopen(fd) as source:
                            i=os.fstat(source.fileno())
                            if not stat.S_ISREG(i.st_mode) or i.st_uid!=0 or i.st_nlink!=1 or stat.S_IMODE(i.st_mode)!=0o644 or not 0<i.st_size<=2048:continue
                            value=dependency_summary(json.load(source),component,now)
                        if value is not None:last[component]=value
                    except (OSError,ValueError,TypeError):continue
                try:
                    fd=os.open(directory/"review-apply.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                    with os.fdopen(fd) as source:
                        i=os.fstat(source.fileno())
                        if stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and stat.S_IMODE(i.st_mode)==0o644 and 0<i.st_size<=2048:
                            review_last=review_attempt(json.load(source),now)
                except (OSError,ValueError,TypeError):pass
        ages=[]
        for request in COMPONENT_QUEUE.glob("*.component-request"):
            i=request.lstat()
            if JOB_ID.fullmatch(request.name.removesuffix(".component-request")) and stat.S_ISREG(i.st_mode) and i.st_uid==os.geteuid():
                ages.append(max(0,min(86400,now-int(i.st_mtime))))
        if ages:pending=max(ages)
        return {"available":True,"blocked":blocked,"pending_age":pending,"last":last,"review_last":review_last,
                "sftp_ready":sftp_registry([]).get("password_available") is True,
                "python_ready":python_readiness().get("available") is True}
    except (OSError,ValueError,TypeError):return {"available":False}


def validate_dependency_request(params):
    if not isinstance(params,dict):return False
    if params.get("component")=="review":
        if params.get("action")=="review-plan":return set(params)=={"component","action"}
        return (params.get("action")=="review-apply" and set(params)=={"component","action","approval","snapshot"}
                and params["snapshot"] is True and isinstance(params["approval"],str)
                and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)
    if params.get("component") not in DEPENDENCY_ALLOWED:return False
    if params.get("action")=="plan":return set(params)=={"component","action"}
    if params.get("action")=="sftp-smoke":
        return set(params)=={"component","action","snapshot"} and params["component"]=="sftp-password" and params["snapshot"] is True
    if params.get("action")=="python-smoke":
        return set(params)=={"component","action","snapshot"} and params["component"]=="python" and params["snapshot"] is True
    return (params.get("action")=="apply" and set(params)=={"component","action","approval","snapshot"}
            and params.get("snapshot") is True and isinstance(params.get("approval"),str)
            and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)


def dependency_plan(value):
    if not isinstance(value,dict) or set(value)!={"component","upgrades","installations","active_build","rollback_build","approval"}:
        raise ValueError("invalid dependency plan")
    if (value["component"] not in DEPENDENCY_ALLOWED or type(value["active_build"]) is not int
            or type(value["rollback_build"]) is not int or not 196<=value["rollback_build"]<value["active_build"]<=999999
            or not isinstance(value["approval"],str) or not re.fullmatch(r"[a-f0-9]{64}",value["approval"])):
        raise ValueError("invalid dependency plan")
    names=set()
    for field,keys in (("upgrades",{"name","from","to"}),("installations",{"name","to"})):
        rows=value[field]
        if not isinstance(rows,list) or len(rows)>80:raise ValueError("invalid packages")
        for row in rows:
            if not isinstance(row,dict) or set(row)!=keys:raise ValueError("invalid package")
            name=row["name"]
            if not isinstance(name,str) or not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?",name) or len(name)>100 or name in names:
                raise ValueError("invalid package")
            names.add(name)
            for key in keys-{"name"}:
                if not isinstance(row[key],str) or len(row[key])>100 or not re.fullmatch(r"[0-9][A-Za-z0-9.+:~\-]*",row[key]):
                    raise ValueError("invalid version")
    if not 0<len(names)<=80 or len(json.dumps(value,separators=(",",":")))>7000:raise ValueError("invalid package plan")
    return value


def review_plan(value):
    causes={"no-block","before-mutation","job-history","apt-review","sftp-review","python-review",
            "sftp-bootstrap","sftp-active","package-state","policy","services","unknown"}
    if (not isinstance(value,dict) or set(value)!={"blocked","safe","cause","approval"}
            or type(value["blocked"]) is not bool or type(value["safe"]) is not bool
            or not isinstance(value["cause"],str) or value["cause"] not in causes
            or (value["safe"] and (not value["blocked"] or value["cause"]!="before-mutation"
                or not isinstance(value["approval"],str) or re.fullmatch(r"[a-f0-9]{64}",value["approval"]) is None))
            or (not value["safe"] and value["approval"] is not None)):
        raise ValueError("invalid review plan")
    return value


def queue_component(request_id, component):
    maintenance=isinstance(component,dict)
    if not (validate_dependency_request(component) if maintenance else component in COMPONENT_ALLOWED):
        raise OSError("invalid component")
    info = COMPONENT_RESULTS.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise OSError("component worker unavailable")
    with COMPONENT_LOCK:
        # A blocker is visible even when its contents are root-only. Do not
        # let ordinary jobs enter the queue until the separate review clears.
        if os.path.lexists(COMPONENT_RESULTS/"needs-review") and not (maintenance and component["component"]=="review"):
            raise OSError("component review required")
        target = COMPONENT_QUEUE / (request_id + ".component-request")
        if (external_sftp_busy() or os.path.lexists(QA_RESULTS/"auto-running") or any(COMPONENT_QUEUE.glob("*.qa-request")) or any(COMPONENT_QUEUE.glob("*.sftp-request")) or len(list(COMPONENT_QUEUE.glob("*.component-request"))) >= 1 or
                (maintenance and any(any(COMPONENT_QUEUE.glob(pattern)) for pattern in ("*.hosting-request","*.data-request","*.request"))) or
                len(list(COMPONENT_RESULTS.glob("*.json"))) >= 100 or
                os.path.lexists(target) or (COMPONENT_RESULTS / (request_id + ".json")).exists()):
            raise OSError("component job already pending")
        fd, name = tempfile.mkstemp(prefix=".component-", dir=COMPONENT_QUEUE)
        try:
            with os.fdopen(fd, "w") as out:
                out.write(json.dumps(component,separators=(",",":")) if maintenance else component)
                out.flush()
                os.fsync(out.fileno())
            os.replace(name, target)
        finally:
            if os.path.lexists(name):
                os.unlink(name)
    return {"status": "queued", "request_id": request_id}


def component_status(job):
    path = COMPONENT_RESULTS / (job + ".json")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink!=1 or info.st_mode & 0o022 or not 0<info.st_size<=8192:
                return {"status": "unknown"}
            value = json.load(source)
        status = value.get("status") if isinstance(value, dict) else None
        if status in ("running", "prepared", "sftp-ready", "python-ready", "review-cleared", "refused", "review") and set(value)=={"status"}:
            return {"status": status}
        if status=="review-refused" and set(value)=={"status","reason"} and isinstance(value["reason"],str) and value["reason"] in REVIEW_FAILURES:
            return {"status":status,"reason":value["reason"]}
        if status=="plan" and set(value)=={"status","plan"}:
            return {"status":"plan","plan":dependency_plan(value["plan"])}
        if status=="review-plan" and set(value)=={"status","review"}:
            return {"status":"review-plan","review":review_plan(value["review"])}
    except (OSError, ValueError):
        pass
    return {"status": "queued" if (COMPONENT_QUEUE / (job + ".component-request")).is_file() else "unknown"}


DATA_RESULTS = Path("/var/lib/vps-control-site-data-worker")
HOSTING_RESULTS = Path("/var/lib/vps-control-hosting-worker")


def python_readiness():
    try:
        info=HOSTING_RESULTS.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:
            return {"available":False}
        fd=os.open(HOSTING_RESULTS/"python-ready.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd) as source:
            info=os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid()
                    or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o640 or not 0<info.st_size<=128):
                return {"available":False}
            value=json.load(source)
        return {"available":isinstance(value,dict) and set(value)=={"version","python_ready"}
                and type(value["version"]) is int and value["version"]==1 and value["python_ready"] is True}
    except (OSError,ValueError):return {"available":False}
DATA_ACTIONS = {
    ("files", "list"): {"path", "offset"}, ("files", "download"): {"path"},
    ("files", "mkdir"): {"path"}, ("files", "upload"): {"path", "content"},
    ("files", "replace"): {"path", "content", "sha256"}, ("files", "move"): {"path", "destination"},
    ("files", "remove"): {"path"}, ("files", "chmod"): {"path", "mode"},
    ("sqlite", "list"): {"offset"}, ("sqlite", "create"): {"name"},
    ("sqlite", "tables"): {"name", "offset"}, ("sqlite", "rows"): {"name", "table", "offset"},
    ("sqlite", "backup"): {"name", "backup"}, ("sqlite", "restore"): {"name", "backup"},
    ("logs","tail"): {"name"},
}
DATA_READS = {"list", "download", "tables", "rows","tail"}
DATA_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,47}")
DATA_SQLITE_READ_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,47}(?:\.(?:sqlite3|sqlite|db))?")
DATA_PART = re.compile(r"[a-zA-Z0-9_][-a-zA-Z0-9_. ]{0,126}")


def validate_site_data(p):
    if not isinstance(p, dict) or not all(isinstance(p.get(key), str) for key in ("kind","action","slug")):
        return False
    fields = DATA_ACTIONS.get((p["kind"], p["action"]))
    if fields is None or set(p) != fields | {"kind","action","slug"}:
        return False
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]", p["slug"]):
        return False
    for key in fields:
        value = p[key]
        if key == "offset":
            if type(value) is not int or not 0 <= value <= 100000:
                return False
            continue
        if not isinstance(value, str):
            return False
        if key in ("path","destination"):
            if value == "" and key == "path" and p["action"] == "list":
                continue
            names = value.split("/")
            if len(names)>12 or any(not DATA_PART.fullmatch(x) or x.endswith((".", " ")) for x in names):
                return False
        elif p["kind"]=="logs" and key=="name":
            if value not in {"php-error.log","python-error.log","application.log"}:return False
        elif key in ("name","backup"):
            pattern=DATA_SQLITE_READ_NAME if p["kind"]=="sqlite" and key=="name" and p["action"] in ("tables","rows") else DATA_NAME
            if not pattern.fullmatch(value):
                return False
        elif key == "table":
            if not 0 < len(value) <= 128 or "\0" in value:
                return False
        elif key == "sha256":
            if not re.fullmatch(r"[0-9a-f]{64}", value):
                return False
        elif key == "mode":
            if value not in ("600","640","644","700","750","755"):
                return False
        elif key == "content":
            if len(value)>2732:
                return False
            try:
                if len(base64.b64decode(value,validate=True))>2048:
                    return False
            except (ValueError,binascii.Error):
                return False
    return True


def validate_hosting(params):
    if not isinstance(params,dict):return False
    if params.get("action") in ("mariadb-host-status","mariadb-host-plan"):return set(params)=={"action"}
    if params.get("action")=="mariadb-host-apply":
        return (set(params)=={"action","approval","snapshot"} and params["snapshot"] is True
                and isinstance(params["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)
    if params.get("action")=="backup-status":return set(params)=={"action"}
    if params.get("action")=="redis-status":return set(params)=={"action"}
    if params.get("action")=="redis-smoke":return set(params)=={"action","snapshot"} and params["snapshot"] is True
    if params.get("action")=="timezone-plan":return set(params)=={"action"}
    if params.get("action")=="timezone-apply":
        return (set(params)=={"action","approval","snapshot"} and params["snapshot"] is True
                and isinstance(params["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)
    if params.get("action")=="schema-plan":return set(params)=={"action"}
    if params.get("action")=="schema-apply":
        return set(params)=={"action","approval"} and isinstance(params["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None
    if params.get("action")=="dns-zone-enable":return set(params)=={"action"}
    if params.get("action")=="dns-zone-configure":
        return (set(params)=={"action","zone_name","zone_id","ciphertext"}
                and isinstance(params["zone_name"],str) and 1<=len(params["zone_name"])<=253
                and re.fullmatch(r"[a-z0-9.-]+",params["zone_name"]) is not None
                and isinstance(params["zone_id"],str) and re.fullmatch(r"[a-f0-9]{32}",params["zone_id"]) is not None
                and isinstance(params["ciphertext"],str) and re.fullmatch(r"[A-Za-z0-9+/]{512}",params["ciphertext"]) is not None)
    if (not isinstance(params,dict) or not isinstance(params.get("slug"),str)
            or not re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",params["slug"])
            or not isinstance(params.get("action"),str)):
        return False
    if params["action"] in {"backup-active-restore-plan","backup-active-restore-apply"}:
        applying=params["action"].endswith("-apply")
        keys={"action","slug","fingerprint","archive_id"}|({"approval","snapshot","downtime"} if applying else set())
        return (set(params)==keys and all(type(params[k]) is str and re.fullmatch(r"[a-f0-9]{64}",params[k]) is not None for k in ("fingerprint","archive_id"))
                and (not applying or (params["snapshot"] is True and params["downtime"] is True and isinstance(params["approval"],str)
                     and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)))
    if params["action"] in {"backup-active-plan","backup-active-apply"}:
        action=params["action"];keys={"action","slug","fingerprint","admitted_bytes"}
        applying=action.endswith("-apply")
        if applying:keys|={"approval","snapshot","downtime"}
        return (set(params)==keys and isinstance(params["fingerprint"],str) and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and type(params["admitted_bytes"]) is int and params["admitted_bytes"] in (1<<20,4<<20,8<<20,16<<20,32<<20)
                and (not applying or (params["snapshot"] is True and params["downtime"] is True and isinstance(params["approval"],str)
                     and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)))
    if params["action"] in {"backup-site-list","backup-site-verify-plan","backup-site-verify-apply","backup-site-restore-plan","backup-site-restore-apply"}:
        action=params["action"];keys={"action","slug","fingerprint"}
        if action=="backup-site-list":keys|={"offset"}
        else:keys|={"archive_id"}
        if action.endswith("-apply"):keys|={"approval","snapshot"}
        return (set(params)==keys and isinstance(params["fingerprint"],str) and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and (type(params["offset"]) is int and 0<=params["offset"]<=60 if action=="backup-site-list"
                     else isinstance(params["archive_id"],str) and re.fullmatch(r"[a-f0-9]{64}",params["archive_id"]) is not None)
                and (not action.endswith("-apply") or (params["snapshot"] is True and isinstance(params["approval"],str)
                     and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)))
    if params["action"] in {"backup-site-init-plan","backup-site-init-apply","backup-site-key-plan","backup-site-key-apply"}:
        keys={"action","slug","fingerprint"}
        applying=params["action"].endswith("-apply")
        if applying:keys|={"approval","snapshot"}
        return (set(params)==keys and isinstance(params["fingerprint"],str)
                and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and (not applying or (params["snapshot"] is True and isinstance(params["approval"],str)
                    and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)))
    if params["action"] in {"backup-site-plan","backup-site-apply"}:
        keys={"action","slug","fingerprint","admitted_bytes"}
        if params["action"]=="backup-site-apply":keys|={"approval","snapshot"}
        return (set(params)==keys and isinstance(params["fingerprint"],str)
                and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and type(params["admitted_bytes"]) is int and 0<params["admitted_bytes"]<=32*1024*1024
                and (params["action"]=="backup-site-plan" or (params["snapshot"] is True
                    and isinstance(params["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)))
    if params["action"] in {"mariadb-tenant-plan","mariadb-tenant-apply"}:
        keys={"action","slug","fingerprint"}
        if params["action"]=="mariadb-tenant-apply":keys|={"approval","snapshot"}
        return (set(params)==keys and isinstance(params["fingerprint"],str)
                and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and (params["action"]=="mariadb-tenant-plan" or (params["snapshot"] is True
                    and isinstance(params["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)))
    if params["action"] in {"redis-plan","redis-apply"}:
        keys={"action","slug","fingerprint","operation"}
        if params["action"]=="redis-apply":keys|={"approval","snapshot"}
        return (set(params)==keys and isinstance(params["operation"],str) and params["operation"] in {"activate","deactivate"}
                and isinstance(params["fingerprint"],str) and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and (params["action"]=="redis-plan" or (params["snapshot"] is True
                     and isinstance(params["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",params["approval"]) is not None)))
    if params["action"]=="python-deploy":
        if (set(params)!={"action","slug","fingerprint","source","source_sha","snapshot"}
                or params["snapshot"] is not True
                or not isinstance(params["fingerprint"],str) or not re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"])
                or not isinstance(params["source_sha"],str) or not re.fullmatch(r"[a-f0-9]{64}",params["source_sha"])
                or not isinstance(params["source"],str) or not 0<len(params["source"])<=2732):
            return False
        try:
            source=base64.b64decode(params["source"],validate=True)
            source.decode("utf-8",errors="strict")
            return 0<len(source)<=2048 and b"\0" not in source and hashlib.sha256(source).hexdigest()==params["source_sha"]
        except (ValueError,binascii.Error):return False
    if params["action"] in {"remove","remove-resume"}:
        return (set(params)=={"slug","action","fingerprint","domain"}
                and isinstance(params["fingerprint"],str) and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and isinstance(params["domain"],str) and 1<=len(params["domain"])<=253
                and re.fullmatch(r"[a-z0-9.-]+",params["domain"]) is not None)
    if params["action"]=="php-profile":
        return (set(params)=={"slug","action","fingerprint","workers"}
                and isinstance(params["fingerprint"],str) and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and type(params["workers"]) is int and params["workers"] in {1,2})
    if params["action"]=="logs-enable":
        return (set(params)=={"slug","action","fingerprint"}
                and isinstance(params["fingerprint"],str) and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None)
    if params["action"]=="publish":
        return (set(params)=={"slug","action","fingerprint","retry"}
                and isinstance(params["fingerprint"],str) and re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]) is not None
                and type(params["retry"]) is bool)
    if params["action"]=="dns-configure":
        return (set(params)=={"slug","action","zone_name","zone_id","ciphertext"}
                and isinstance(params["zone_name"],str) and 1<=len(params["zone_name"])<=253
                and re.fullmatch(r"[a-z0-9.-]+",params["zone_name"]) is not None
                and isinstance(params["zone_id"],str) and re.fullmatch(r"[a-f0-9]{32}",params["zone_id"]) is not None
                and isinstance(params["ciphertext"],str) and re.fullmatch(r"[A-Za-z0-9+/]{512}",params["ciphertext"]) is not None)
    return set(params)=={"slug","action"} and params["action"] in ("reserve","activate","dns-create","tls-enable")


SFTP_RESULTS=Path("/var/lib/vps-control-sftp-worker")


def validate_sftp(params):
    if not isinstance(params,dict) or params.get("action") not in ("grant","grant-password","revoke","recover-first","private-refresh","private-clear"):return False
    expected={"action","slug","fingerprint"}|({"key"} if params["action"]=="grant" else ({"ciphertext"} if params["action"]=="grant-password" else set()))
    if set(params)!=expected or not isinstance(params.get("slug"),str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",params["slug"]) or not isinstance(params.get("fingerprint"),str) or not re.fullmatch(r"[a-f0-9]{64}",params["fingerprint"]):return False
    if params["action"] in {"revoke","recover-first","private-refresh","private-clear"}:return True
    if params["action"]=="grant-password":
        cipher=params.get("ciphertext")
        return isinstance(cipher,str) and re.fullmatch(r"[A-Za-z0-9+/]{512}",cipher) is not None
    key=params.get("key")
    if not isinstance(key,str) or not 40<=len(key)<=500 or any(c in key for c in "\r\n\t\x00"):return False
    parts=key.split();
    if len(parts)<2 or parts[0]!="ssh-ed25519" or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}",parts[1]):return False
    try:raw=base64.b64decode(parts[1],validate=True)
    except (ValueError,binascii.Error):return False
    return len(raw)==51 and raw[:19]==struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)


def sftp_metadata(value,slugs):
    """Strict root metadata parser, with no credential digest exposure."""
    if not isinstance(value,dict) or set(value) not in ({"status","records"},{"status","records","password_ready"}) or value["status"]!="ready" or not isinstance(value["records"],list) or len(value["records"])>100:raise ValueError()
    mixed="password_ready" in value
    if mixed and type(value["password_ready"]) is not bool:raise ValueError()
    result=[];seen=set();logins=set()
    for row in value["records"]:
        if not isinstance(row,dict) or not isinstance(row.get("slug"),str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",row["slug"]) or row["slug"] in seen:raise ValueError()
        if not mixed:
            if set(row)!={"slug","fingerprint"}:raise ValueError()
            method="key"
        else:
            method=row.get("method")
            expected={"slug","method","fingerprint"} if method=="key" else {"slug","method"}
            if method not in {"key","password"} or set(row)-{"login","private_export"}!=expected:raise ValueError()
            if "private_export" in row:
                export=row["private_export"]
                if type(export) is not dict or set(export)!={"files","bytes","created_at"} or type(export["files"]) is not int or not 0<=export["files"]<=19 or type(export["bytes"]) is not int or not 0<=export["bytes"]<=64*1024*1024 or type(export["created_at"]) is not int or not 0<export["created_at"]<=int(time.time())+60:raise ValueError()
            if "login" in row:
                login=row["login"]
                if not isinstance(login,str) or not (login=="vps-site-"+row["slug"] or
                    (re.fullmatch(r"[a-z](?:[a-z0-9-]{0,30}[a-z0-9])?",login) and not login.startswith(("vps-","systemd-","cdns-"))
                     and login not in {"root","admin","administrator","sshd","nobody","www-data","daemon","system","ftp","sftp","backup","operator","postmaster","mail","sudo","cdns"})):raise ValueError()
                if login in logins:raise ValueError()
                logins.add(login)
        if method=="key" and (not isinstance(row.get("fingerprint"),str) or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}",row["fingerprint"])):raise ValueError()
        seen.add(row["slug"])
        if row["slug"] in slugs:result.append(row)
    return {"available":True,"password_available":value.get("password_ready",False),"records":result}

def sftp_registry(slugs):
    try:
        info=SFTP_RESULTS.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:raise ValueError()
        fd=os.open(SFTP_RESULTS/"registry.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd) as source:
            i=os.fstat(source.fileno())
            if not stat.S_ISREG(i.st_mode) or i.st_uid!=0 or i.st_gid!=os.getegid() or i.st_nlink!=1 or stat.S_IMODE(i.st_mode)!=0o640 or not 0<i.st_size<=32768:raise ValueError()
            value=json.load(source)
        return sftp_metadata(value,slugs)
    except (OSError,ValueError,TypeError):return {"available":False,"password_available":False,"records":[]}


def queue_sftp(request_id,params):
    if not validate_sftp(params):raise OSError("SFTP worker unavailable")
    status=sftp_registry([params["slug"]])
    if params["action"]!="recover-first" and (not status["available"] or (params["action"]=="grant-password" and not status["password_available"])):raise OSError("SFTP worker unavailable")
    if params["action"]=="recover-first" and status["available"]:raise OSError("SFTP recovery not needed")
    if params["action"] in {"private-refresh","private-clear"} and not any(r["slug"]==params["slug"] and "login" in r for r in status["records"]):raise OSError("SFTP site unavailable")
    return queue_site_job(request_id,params,SFTP_RESULTS,"sftp",1)


FIREWALL_STATUS=Path("/var/lib/vps-control-firewall-status")


def firewall_info(*,now=None):
    now=int(time.time()) if now is None else now
    unknown={"status":"unavailable","checked_at":None}
    try:
        folder=FIREWALL_STATUS.lstat()
        if not stat.S_ISDIR(folder.st_mode) or folder.st_uid!=0 or folder.st_gid!=os.getegid() or stat.S_IMODE(folder.st_mode)!=0o750:return unknown
        fd=os.open(FIREWALL_STATUS/"status.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o640 or not 0<info.st_size<=256:return unknown
            raw=os.read(fd,257)
            if len(raw)!=info.st_size:return unknown
            value=json.loads(raw,object_pairs_hook=unique_members,parse_constant=invalid_constant)
        finally:os.close(fd)
        if type(value) is not dict or set(value)!={"status","checked_at"} or value["status"] not in {"not-configured","review","unavailable"} or type(value["checked_at"]) is not int or not 0<value["checked_at"]<=now+30:return unknown
        if now-value["checked_at"]>420:return {"status":"stale","checked_at":value["checked_at"]}
        return value
    except (OSError,ValueError,TypeError):return unknown


QA_RESULTS=Path("/var/lib/vps-control-qa-updater")


def valid_qa_schedule(mode,slot):
    return (mode=="interval" and slot is None) or (mode=="daily" and isinstance(slot,str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",slot) is not None)


def validate_qa(params):
    if not isinstance(params,dict):return False
    if params.get("action") in ("check","auto-enable","auto-disable"):return set(params)=={"action"}
    if params.get("action")=="auto-schedule":
        return set(params)=={"action","mode","time"} and valid_qa_schedule(params["mode"],params["time"])
    if params.get("action")=="configure":
        return set(params)=={"action","ciphertext"} and isinstance(params["ciphertext"],str) and re.fullmatch(r"[A-Za-z0-9+/]{512}",params["ciphertext"]) is not None
    if params.get("action")=="deploy":
        return set(params)=={"action","sha"} and isinstance(params["sha"],str) and re.fullmatch(r"[a-f0-9]{40}",params["sha"]) is not None
    return False


def queue_qa(request_id,params):
    if not validate_qa(params):raise ValueError("invalid QA request")
    return queue_site_job(request_id,params,QA_RESULTS,"qa",1)


def qa_auto_info():
    try:
        path=QA_RESULTS/"auto.json"
        if not os.path.lexists(path):return {"auto":"disabled"}
        def protected(file):
            i=file.lstat();return stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_gid==os.getegid() and i.st_nlink==1 and stat.S_IMODE(i.st_mode)==0o640 and i.st_size<=4096
        if not protected(path):return {"auto":"unavailable"}
        value=json.loads(path.read_text());status=value.get("status") if isinstance(value,dict) else None
        if status not in ("disabled","waiting","installing","blocked"):return {"auto":"unavailable"}
        enabled=value.get("enabled");due=value.get("next_check");build=value.get("last_build")
        if type(enabled) is not bool or enabled!=(status in ("waiting","installing")) or type(due) is not int or due<0:return {"auto":"unavailable"}
        flag=QA_RESULTS/"auto-enabled";running=QA_RESULTS/"auto-running"
        if enabled and (not protected(flag) or flag.read_bytes()!=b"qa-only\n"):return {"auto":"unavailable"}
        if os.path.lexists(running):
            if not protected(running) or running.read_bytes()!=b"qa-only\n":return {"auto":"unavailable"}
            if status=="waiting":status="checking"
        result={"auto":status,"auto_next_check":due}
        schedule=QA_RESULTS/"auto-schedule.json"
        if not os.path.lexists(schedule):
            result.update({"auto_mode":"interval","auto_time":None})
        elif protected(schedule):
            v=json.loads(schedule.read_text())
            if isinstance(v,dict) and set(v)=={"version","mode","time","timezone"} and type(v["version"]) is int and v["version"]==1 and v["timezone"]=="America/Sao_Paulo" and valid_qa_schedule(v["mode"],v["time"]):
                result.update({"auto_mode":v["mode"],"auto_time":v["time"]})

        if isinstance(build,str) and re.fullmatch(r"[0-9]{6}",build):result["auto_build"]=build
        report=QA_RESULTS/"auto-health.json"
        if os.path.lexists(report) and protected(report):
            try:
                r=json.loads(report.read_text())
                if isinstance(r,dict) and set(r)=={"status","checked_at"} and r["status"] in ("done","blocked","current","check_failed","disk","busy","outside_window") and type(r["checked_at"]) is int and r["checked_at"]>=0:
                    result.update({"auto_result":r["status"],"auto_checked_at":r["checked_at"]})
            except (OSError,ValueError,TypeError):pass
        return result
    except (OSError,ValueError,TypeError):return {"auto":"unavailable"}


def qa_info():
    try:
        info=QA_RESULTS.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:return {"enabled":False,"configured":False}
        public=Path("/etc/vps-control-panel/github-qa-ingress.pub.pem").lstat()
        if not stat.S_ISREG(public.st_mode) or public.st_uid!=0 or public.st_nlink!=1 or stat.S_IMODE(public.st_mode)!=0o644:return {"enabled":False,"configured":False}
        token=Path("/etc/vps-control-panel/github-qa-read.token")
        if not os.path.lexists(token):return {"enabled":True,"configured":False,**qa_auto_info()}
        info=token.lstat()
        return {"enabled":True,"configured":bool(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600),**qa_auto_info()}
    except OSError:return {"enabled":False,"configured":False}


def queue_site_data(request_id, params):
    if not validate_site_data(params):
        raise ValueError("invalid site data")
    return queue_site_job(request_id, params, DATA_RESULTS, "data", 4)


BACKUP_ACTIONS=frozenset({"backup-site-plan","backup-site-apply","backup-site-init-plan","backup-site-init-apply","backup-site-key-plan","backup-site-key-apply","backup-site-list","backup-site-verify-plan","backup-site-verify-apply","backup-site-restore-plan","backup-site-restore-apply","backup-active-plan","backup-active-apply","backup-active-restore-plan","backup-active-restore-apply"})
def active_build_path(entry):
    """Production agent is copied OUTSIDE the panel application tree."""
    entry=Path(entry)
    if entry==Path("/opt/vps-control/agent/server.py"):
        return Path("/opt/vps-control-panel/BUILD")
    # Source checkout and exact integration fixture. Do not search arbitrary
    # parent paths or fall back to an unrelated BUILD file on the host.
    if entry.name=="server.py" and entry.parent.name=="src" and entry.parent.parent.name=="agent":
        return entry.parents[2]/"BUILD"
    raise ValueError("unknown agent layout")

def active_build():
    entry=Path(__file__).resolve();path=active_build_path(entry)
    if entry==Path("/opt/vps-control/agent/server.py"):
        if path.resolve()!=path:raise ValueError("noncanonical build")
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        with os.fdopen(fd,"rb") as source:
            info=os.fstat(source.fileno())
            if not (stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                    and not info.st_mode&0o022 and 6<=info.st_size<=7):
                raise ValueError("invalid active build metadata")
            value=source.read(8).decode("ascii").strip()
    else:value=path.read_text().strip()
    if not re.fullmatch(r"[0-9]{6}",value):raise ValueError("invalid active build version")
    return value

BACKUP_READY_REASONS={
    "not-prepared":{"not-prepared"},"prepared":{"ready"},
    "review":{"storage-base","active-recovery","log-recovery","legacy-layout","partial-setup","cipher-account","setup-journal","review-unknown"}}
def site_backup_readiness(now=None):
    """Read fixed root-owned metadata; never archive contents or error details."""
    reason="projection-missing"
    try:
        now=int(time.time()) if now is None else now
        root=HOSTING_RESULTS.lstat()
        if not (stat.S_ISDIR(root.st_mode) and root.st_uid==0 and root.st_gid==os.getegid() and stat.S_IMODE(root.st_mode)==0o750):
            return {"status":"unavailable","reason":"projection-invalid"}
        fd=os.open(HOSTING_RESULTS/"site-backup-ready.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        reason="projection-invalid"
        with os.fdopen(fd,"rb") as source:
            info=os.fstat(source.fileno())
            if not (stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_gid==os.getegid() and info.st_nlink==1
                    and stat.S_IMODE(info.st_mode)==0o640 and 0<info.st_size<=256):return {"status":"unavailable","reason":reason}
            data=json.loads(source.read(257))
        build=active_build()
        if type(data) is not dict or set(data) not in ({"build","status","checked_at"},{"build","status","reason","checked_at"}):
            return {"status":"unavailable","reason":reason}
        if type(data["status"]) is not str or data["status"] not in BACKUP_READY_REASONS or type(data["checked_at"]) is not int:
            return {"status":"unavailable","reason":reason}
        if data["build"]!=build:return {"status":"unavailable","reason":"projection-version"}
        if not 0<=now-data["checked_at"]<=45:return {"status":"unavailable","reason":"projection-stale"}
        status=data["status"]
        detail=data.get("reason",{"not-prepared":"not-prepared","prepared":"ready","review":"review-unknown"}[status])
        if type(detail) is not str or detail not in BACKUP_READY_REASONS[status]:return {"status":"unavailable","reason":reason}
        return {"status":status,"reason":detail}
    except (OSError,ValueError,TypeError):return {"status":"unavailable","reason":reason}

def queue_hosting(request_id, params):
    if not validate_hosting(params):
        raise ValueError("invalid hosting request")
    if params.get("action") in BACKUP_ACTIONS:
        state=site_backup_readiness()["status"]
        expected="not-prepared" if params["action"].startswith("backup-site-init-") else "prepared"
        if state!=expected:raise OSError("backup worker not ready")
    if params.get("action")=="python-deploy" and not python_readiness().get("available"):
        raise OSError("Python not homologated")
    return queue_site_job(request_id, params, HOSTING_RESULTS, "hosting", 1)


def queue_site_job(request_id, params, results, suffix, limit):
    if not JOB_ID.fullmatch(request_id):
        raise ValueError("invalid request id")
    info=results.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or info.st_mode & 0o027:
        raise OSError("site data worker unavailable")
    with COMPONENT_LOCK:
        if external_sftp_busy() or os.path.lexists(QA_RESULTS/"auto-running"):raise OSError("QA/SFTP maintenance pending")
        if suffix in ("qa","sftp") or (suffix=="hosting" and params.get("action") in {"schema-plan","schema-apply","python-deploy","logs-enable","php-profile","timezone-plan","timezone-apply","redis-status","redis-smoke","redis-plan","redis-apply","backup-status","backup-site-plan","backup-site-apply","backup-site-init-plan","backup-site-init-apply","backup-site-key-plan","backup-site-key-apply","backup-site-list","backup-site-verify-plan","backup-site-verify-apply","backup-site-restore-plan","backup-site-restore-apply","backup-active-plan","backup-active-apply","backup-active-restore-plan","backup-active-restore-apply","mariadb-host-status","mariadb-host-plan","mariadb-host-apply","mariadb-tenant-plan","mariadb-tenant-apply"}):
            if any(any(COMPONENT_QUEUE.glob(pattern)) for pattern in ("*.hosting-request","*.data-request","*.component-request","*.request","*.qa-request","*.sftp-request")):raise OSError("operations pending")
        elif any(COMPONENT_QUEUE.glob("*.qa-request")) or any(COMPONENT_QUEUE.glob("*.sftp-request")):raise OSError("QA/SFTP update pending")
        target=COMPONENT_QUEUE/(request_id+"."+suffix+"-request")
        if (len(list(COMPONENT_QUEUE.glob("*."+suffix+"-request")))>=limit or
                len(list(results.glob("*.json")))>=100 or
                os.path.lexists(target) or os.path.lexists(results/(request_id+".json"))):
            raise OSError("site data queue full")
        fd,name=tempfile.mkstemp(prefix=".site-"+suffix+"-",dir=COMPONENT_QUEUE)
        try:
            with os.fdopen(fd,"w") as out:
                json.dump(params,out,ensure_ascii=True)
                out.flush()
                os.fsync(out.fileno())
            os.replace(name,target)
        finally:
            if os.path.lexists(name):
                os.unlink(name)
    return {"status":"queued","request_id":request_id}


def site_data_status(job):
    return site_job_status(job, DATA_RESULTS, "data")


def hosting_status(job):
    return site_job_status(job, HOSTING_RESULTS, "hosting")


def site_job_status(job, results, suffix):
    if not JOB_ID.fullmatch(job):
        return {"status":"unknown"}
    path=results/(job+".json")
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd) as source:
            info=os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid()
                    or info.st_mode & 0o027 or info.st_size>7000):
                return {"status":"unknown"}
            value=json.load(source)
        if isinstance(value,dict) and value.get("status") in ("running","done","failed","review","too_large"):
            return value
    except (OSError,ValueError):
        pass
    return {"status":"queued" if (COMPONENT_QUEUE/(job+"."+suffix+"-request")).is_file() else "unknown"}


def valid_tls_slugs(params):
    slugs=params.get("slugs")
    return (set(params)=={"slugs"} and isinstance(slugs,list) and 1<=len(slugs)<=40
            and all(isinstance(v,str) and re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",v) for v in slugs)
            and len(set(slugs))==len(slugs))


def tls_metadata(value,slug,now):
    if not isinstance(value,dict) or set(value)!={"slug","domains","checked_at","expires_at"} or value["slug"]!=slug:
        return None
    names=value["domains"];checked=value["checked_at"];expiry=value["expires_at"]
    if (not isinstance(names,list) or not 1<=len(names)<=10
            or any(not isinstance(v,str) or not 1<=len(v)<=253 or not re.fullmatch(r"[a-z0-9.-]+",v) for v in names)
            or len(set(names))!=len(names) or type(checked) is not int or type(expiry) is not int
            or not 0<checked<=now+300 or not checked<expiry<=checked+366*86400):
        return None
    return {"domains_sha256":hashlib.sha256("\n".join(sorted(names)).encode("ascii")).hexdigest(),
            "checked_at":checked,"expires_at":expiry}


def hosting_tls_status(slugs):
    root=HOSTING_RESULTS/"tls-status"
    try:
        for path in (HOSTING_RESULTS,root):
            info=path.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:
                return {"sites":{}}
    except OSError:return {"sites":{}}
    result={}
    for slug in slugs:
        try:
            fd=os.open(root/(slug+".json"),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd) as source:
                info=os.fstat(source.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid()
                        or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o640 or not 0<info.st_size<=4096):
                    continue
                data=tls_metadata(json.load(source),slug,int(time.time()))
                if data is not None:result[slug]=data
        except (OSError,ValueError):continue
    return {"sites":result}


PUBLICATION_STAGES={"starting","reserve","runtime","runtime-capacity","dns","dns-wait","http","http-capacity","ssl","remove","complete"}


def publication_metadata(value,slug,now):
    if not isinstance(value,dict) or set(value)!={"slug","fingerprint","job","stage","status","updated_at"} or value["slug"]!=slug:
        return None
    if (not isinstance(value["fingerprint"],str) or re.fullmatch(r"[a-f0-9]{64}",value["fingerprint"]) is None
            or not isinstance(value["job"],str) or not JOB_ID.fullmatch(value["job"])
            or not isinstance(value["stage"],str) or value["stage"] not in PUBLICATION_STAGES
            or not isinstance(value["status"],str) or value["status"] not in {"running","done","failed","review"}
            or (value["stage"]=="complete")!=(value["status"]=="done")
            or (value["stage"] in {"http-capacity","runtime-capacity"} and value["status"]!="failed")
            or type(value["updated_at"]) is not int or not 0<value["updated_at"]<=now+300):
        return None
    return {key:value[key] for key in ("fingerprint","job","stage","status","updated_at")}


def hosting_publication_status(slugs):
    root=HOSTING_RESULTS/"publication-status"
    try:
        for path in (HOSTING_RESULTS,root):
            info=path.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:
                return {"sites":{}}
    except OSError:return {"sites":{}}
    result={}
    for slug in slugs:
        try:
            fd=os.open(root/(slug+".json"),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd) as source:
                info=os.fstat(source.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid()
                        or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o640 or not 0<info.st_size<=4096):continue
                data=publication_metadata(json.load(source),slug,int(time.time()))
                if data is not None:result[slug]=data
        except (OSError,ValueError):continue
    return {"sites":result}


def zone_metadata(value):
    if not isinstance(value,list) or len(value)>50:return None
    ids=set();names=set();result=[]
    for item in value:
        if (not isinstance(item,dict) or set(item)!={"zone_id","zone_name","mode","legacy"}
                or not isinstance(item["zone_id"],str) or re.fullmatch(r"[a-f0-9]{32}",item["zone_id"]) is None
                or not isinstance(item["zone_name"],str) or not 1<=len(item["zone_name"])<=253
                or re.fullmatch(r"[a-z0-9.-]+",item["zone_name"]) is None
                or item["mode"] not in ("zone","allowlist") or type(item["legacy"]) is not bool
                or item["zone_id"] in ids or item["zone_name"] in names):return None
        ids.add(item["zone_id"]);names.add(item["zone_name"]);result.append(item)
    return result


def hosting_zones(offset):
    root=HOSTING_RESULTS/"zone-status"
    try:
        for path in (HOSTING_RESULTS,root):
            info=path.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:
                return {"zones":[],"next":None,"available":False}
        fd=os.open(root/"registry.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd) as source:
            info=os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_gid!=os.getegid() or info.st_nlink!=1
                    or stat.S_IMODE(info.st_mode)!=0o640 or not 0<info.st_size<=32768):raise ValueError("unsafe registry status")
            records=zone_metadata(json.load(source))
            if records is None:raise ValueError("invalid registry status")
        page=records[offset:offset+15]
        return {"zones":page,"next":offset+len(page) if offset+len(page)<len(records) else None,"available":True}
    except (OSError,ValueError):return {"zones":[],"next":None,"available":False}


def parse_request(frame):
    """Return the validated correlation ID and the outcome to send."""
    try:
        request = json.loads(
            frame.decode("utf-8"),
            object_pairs_hook=unique_members,
            parse_constant=invalid_constant,
        )
    except (ValueError, RecursionError):
        return None, "invalid_request"

    if not isinstance(request, dict):
        return None, "invalid_request"
    request_id = request_id_from(request)
    if request_id is None or request.keys() != FIELDS:
        return request_id, "invalid_request"
    if type(request["version"]) is not int:
        return request_id, "invalid_request"
    if request["version"] != VERSION:
        return request_id, "unsupported_version"
    if not isinstance(request["operation"], str) or not isinstance(request["params"], dict):
        return request_id, "invalid_request"
    if request["operation"]=="sftp.submit":
        return request_id,"sftp_submit" if validate_sftp(request["params"]) else "invalid_request"
    if request["operation"]=="sftp.info":
        return request_id,"sftp_info" if valid_tls_slugs(request["params"]) and len(request["params"]["slugs"])<=20 else "invalid_request"
    if request["operation"]=="sftp.status":
        p=request["params"];return request_id,"sftp_status" if set(p)=={"id"} and isinstance(p["id"],str) and JOB_ID.fullmatch(p["id"]) else "invalid_request"
    if request["operation"]=="qa.submit":
        return request_id,"qa_submit" if validate_qa(request["params"]) else "invalid_request"
    if request["operation"]=="hosting.backup-info":
        return request_id,"hosting_backup_info" if not request["params"] else "invalid_request"
    if request["operation"]=="firewall.info":
        return request_id,"firewall_info" if not request["params"] else "invalid_request"
    if request["operation"]=="qa.info":
        return request_id,"qa_info" if set(request["params"])==set() else "invalid_request"
    if request["operation"]=="qa.status":
        p=request["params"]
        return request_id,"qa_status" if set(p)=={"id"} and isinstance(p["id"],str) and JOB_ID.fullmatch(p["id"]) else "invalid_request"
    if request["operation"] == "hosting.submit":
        return request_id, "hosting_submit" if validate_hosting(request["params"]) else "invalid_request"
    if request["operation"] == "hosting.zones":
        p=request["params"]
        return request_id,"hosting_zones" if set(p)=={"offset"} and type(p["offset"]) is int and 0<=p["offset"]<=50 else "invalid_request"
    if request["operation"] == "hosting.publication-status":
        return request_id,"hosting_publication_status" if valid_tls_slugs(request["params"]) and len(request["params"]["slugs"])<=20 else "invalid_request"
    if request["operation"] == "hosting.python-info":
        return request_id,"hosting_python_info" if not request["params"] else "invalid_request"
    if request["operation"] == "hosting.tls-status":
        return request_id,"hosting_tls_status" if valid_tls_slugs(request["params"]) else "invalid_request"
    if request["operation"] == "hosting.status":
        params=request["params"]
        valid=set(params)=={"id"} and isinstance(params["id"],str) and JOB_ID.fullmatch(params["id"])
        return request_id, "hosting_status" if valid else "invalid_request"
    if request["operation"] == "site.data.submit":
        return request_id, "data_submit" if validate_site_data(request["params"]) else "invalid_request"
    if request["operation"] == "site.data.status":
        params=request["params"]
        valid=set(params)=={"id"} and isinstance(params["id"],str) and JOB_ID.fullmatch(params["id"])
        return request_id, "data_status" if valid else "invalid_request"
    if request["operation"] == "components.prepare":
        params=request["params"]
        valid=set(params)=={"component"} and isinstance(params["component"],str) and params["component"] in COMPONENT_ALLOWED
        return request_id, "component_prepare" if valid else "invalid_request"
    if request["operation"] == "components.maintenance":
        return request_id,"component_maintenance" if validate_dependency_request(request["params"]) else "invalid_request"
    if request["operation"] == "components.status":
        params = request["params"]
        valid = set(params) == {"id"} and isinstance(params["id"], str) and JOB_ID.fullmatch(params["id"])
        return request_id, "component_status" if valid else "invalid_request"
    if request["operation"] == "components.dependencies":
        return request_id,"dependency_overview" if not request["params"] else "invalid_request"
    if request["operation"] == "python.status":
        params=request["params"]
        if set(params)!={"id"} or not isinstance(params["id"],str) or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",params["id"]):
            return request_id, "invalid_request"
        return request_id, "status"
    if request["operation"] == "python.activate":
        params=request["params"]
        if set(params)!={"slug"} or not isinstance(params["slug"],str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",params["slug"]):
            return request_id, "invalid_request"
        return request_id, "activation"
    if request["operation"] not in ("ping", "components.inventory"):
        return request_id, "unknown_operation"
    if request["params"]:
        return request_id, "invalid_request"
    return request_id, "ok" if request["operation"] == "ping" else "inventory"


def set_remaining_timeout(conn, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("request deadline elapsed")
    conn.settimeout(remaining)


def read_frame(conn, deadline):
    frame = bytearray()
    while len(frame) < MAX_MESSAGE:
        set_remaining_timeout(conn, deadline)
        chunk = conn.recv(MAX_MESSAGE - len(frame))
        if not chunk:
            return None
        head, delimiter, _ = chunk.partition(b"\n")
        frame.extend(head)
        if delimiter:
            return bytes(frame)
    return None


def handle_connection(conn, allowed_uid, deadline):
    """Handle at most one request and always close the accepted socket."""
    operation = "-"
    uid, request_id, outcome = None, None, "transport_error"
    with conn:
        try:
            # The kernel supplies these credentials; no request field carries authority.
            raw = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, CREDENTIALS.size)
            _, uid, _ = CREDENTIALS.unpack(raw)
            if uid != allowed_uid:
                outcome = "unauthorized_peer"
                return

            frame = read_frame(conn, deadline)
            if frame is None:
                outcome = "incomplete_or_oversized"
                return
            request_id, outcome = parse_request(frame)
            if request_id is None:
                return

            backup_info_query=outcome=="hosting_backup_info"
            firewall_info_query=outcome=="firewall_info"
            qa_submit=outcome=="qa_submit";qa_query=outcome=="qa_status";qa_info_query=outcome=="qa_info"
            sftp_submit=outcome=="sftp_submit";sftp_query=outcome=="sftp_status";sftp_info_query=outcome=="sftp_info"
            hosting_submit = outcome == "hosting_submit"
            hosting_query = outcome == "hosting_status"
            hosting_tls_query = outcome == "hosting_tls_status"
            hosting_publication_query=outcome=="hosting_publication_status"
            python_info_query=outcome=="hosting_python_info"
            zones_query=outcome=="hosting_zones"
            data_submit = outcome == "data_submit"
            data_query = outcome == "data_status"
            component_prepare = outcome == "component_prepare"
            component_maintenance = outcome == "component_maintenance"
            component_query = outcome == "component_status"
            dependency_overview=outcome=="dependency_overview"
            status_query = outcome == "status"
            activation = outcome == "activation"
            operation = "python.activate" if activation else ("components.inventory" if outcome == "inventory" else "ping")
            if firewall_info_query:operation="firewall.info"
            if backup_info_query:operation="hosting.backup-info"
            if qa_submit or qa_query or qa_info_query:
                operation="qa.submit" if qa_submit else ("qa.status" if qa_query else "qa.info")
            if sftp_submit or sftp_query or sftp_info_query:
                operation="sftp.submit" if sftp_submit else ("sftp.status" if sftp_query else "sftp.info")
            if component_prepare or component_query or component_maintenance:
                operation = "components.maintenance" if component_maintenance else ("components.prepare" if component_prepare else "components.status")
            if dependency_overview:
                operation="components.dependencies"
            if hosting_submit or hosting_query:
                operation = "hosting.submit" if hosting_submit else "hosting.status"
            if hosting_tls_query:
                operation = "hosting.tls-status"
            if hosting_publication_query:
                operation = "hosting.publication-status"
            if python_info_query:
                operation="hosting.python-info"
            if zones_query:
                operation="hosting.zones"
            if data_submit or data_query:
                operation = "site.data.submit" if data_submit else "site.data.status"
            if outcome in ("inventory", "activation", "status", "component_prepare", "component_maintenance", "component_status", "dependency_overview", "data_submit", "data_status", "hosting_submit", "hosting_status", "hosting_tls_status", "hosting_publication_status", "hosting_python_info", "hosting_zones", "qa_submit", "qa_status", "qa_info", "firewall_info", "hosting_backup_info", "sftp_submit", "sftp_status", "sftp_info"):
                outcome = "ok"
            response = {"version": VERSION, "request_id": request_id, "ok": outcome == "ok"}
            try:
                if outcome == "ok":
                    response["result"] = component_inventory() if operation == "components.inventory" else {"status": "ok"}
                    if qa_submit:response["result"]=queue_qa(request_id,json.loads(frame)["params"])
                    if qa_query:response["result"]=site_job_status(json.loads(frame)["params"]["id"],QA_RESULTS,"qa")
                    if qa_info_query:response["result"]=qa_info()
                    if firewall_info_query:response["result"]=firewall_info()
                    if backup_info_query:response["result"]=site_backup_readiness()
                    if sftp_submit:response["result"]=queue_sftp(request_id,json.loads(frame)["params"])
                    if sftp_query:response["result"]=site_job_status(json.loads(frame)["params"]["id"],SFTP_RESULTS,"sftp")
                    if sftp_info_query:response["result"]=sftp_registry(json.loads(frame)["params"]["slugs"])
                    if status_query:
                        response["result"] = python_status(frame)
                    if activation:
                        response["result"] = queue_python(frame,request_id)
                    if component_prepare:
                        response["result"] = queue_component(request_id,json.loads(frame)["params"]["component"])
                    if component_maintenance:
                        response["result"] = queue_component(request_id,json.loads(frame)["params"])
                    if component_query:
                        response["result"] = component_status(json.loads(frame)["params"]["id"])
                    if dependency_overview:
                        response["result"]=dependencies_overview()
                    if hosting_submit:
                        response["result"] = queue_hosting(request_id,json.loads(frame)["params"])
                    if hosting_query:
                        response["result"] = hosting_status(json.loads(frame)["params"]["id"])
                    if hosting_tls_query:
                        response["result"] = hosting_tls_status(json.loads(frame)["params"]["slugs"])
                    if hosting_publication_query:
                        response["result"]=hosting_publication_status(json.loads(frame)["params"]["slugs"])
                    if python_info_query:
                        response["result"]=python_readiness()
                    if zones_query:
                        response["result"]=hosting_zones(json.loads(frame)["params"]["offset"])
                    if data_submit:
                        response["result"] = queue_site_data(request_id,json.loads(frame)["params"])
                    if data_query:
                        response["result"] = site_data_status(json.loads(frame)["params"]["id"])
                else:
                    response["error"] = {"code": outcome}
            except OSError as error:
                busy={"operations pending","QA update pending","QA automatic update pending","QA/SFTP update pending","site data queue full","fila cheia ou atualizacao pendente","component job already pending"}
                outcome="queue_busy" if str(error) in busy else "worker_unavailable"
                response={"version":VERSION,"request_id":request_id,"ok":False,"error":{"code":outcome}}
            encoded = json.dumps(response, separators=(",", ":")).encode("utf-8") + b"\n"
            set_remaining_timeout(conn, deadline)
            conn.sendall(encoded)
        except TimeoutError:
            outcome = "timeout"
        except (OSError, struct.error):
            outcome = "transport_error"
        finally:
            LOG.info(
                "uid=%s request_id=%s operation=%s outcome=%s",
                uid if uid is not None else "-",
                request_id or "-",
                operation if outcome == "ok" else "-",
                outcome,
            )


def serve(listener, allowed_uid):
    slots = BoundedSemaphore(MAX_CONNECTIONS)

    def handle_and_release(conn, deadline):
        try:
            handle_connection(conn, allowed_uid, deadline)
        finally:
            slots.release()

    with ThreadPoolExecutor(max_workers=MAX_CONNECTIONS, thread_name_prefix="agent") as workers:
        while True:
            # Keep connections beyond the active limit in the systemd listener backlog.
            slots.acquire()
            try:
                conn, _ = listener.accept()
            except BaseException:
                slots.release()
                raise
            try:
                workers.submit(handle_and_release, conn, time.monotonic() + DEADLINE_SECONDS)
            except BaseException:
                conn.close()
                slots.release()
                raise


def activated_listener():
    if (
        os.environ.get("LISTEN_PID") != str(os.getpid())
        or os.environ.get("LISTEN_FDS") != "1"
    ):
        raise RuntimeError("one systemd activation socket is required")

    listener = socket.socket(fileno=3)
    try:
        listener.set_inheritable(False)
        if (
            listener.family != socket.AF_UNIX
            or listener.type != socket.SOCK_STREAM
            or not listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)
            or listener.getsockname() != SOCKET_PATH
        ):
            raise RuntimeError("unexpected activation socket")
    except BaseException:
        listener.close()
        raise
    return listener


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
    if not hasattr(socket, "SO_PEERCRED") or os.geteuid() == 0:
        LOG.error("requires Linux peer credentials and an unprivileged service account")
        return 1
    import pwd

    try:
        allowed_uid = pwd.getpwnam(PANEL_USER).pw_uid
        if allowed_uid == 0 or allowed_uid == os.geteuid():
            raise RuntimeError("the panel must have a separate unprivileged UID")
        with activated_listener() as listener:
            serve(listener, allowed_uid)
    except (KeyError, OSError, RuntimeError) as error:
        LOG.error("startup or listener failure: %s", type(error).__name__)
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
