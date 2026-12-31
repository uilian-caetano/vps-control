"""Run one bounded hosting request using only fixed, root-owned CLIs."""
import base64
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
from server import HOSTING_RESULTS, COMPONENT_QUEUE, JOB_ID, validate_hosting, publication_metadata, zone_metadata
from site_data_worker import publish, read_request
from hosting_dispatch import exclusive,destination

STATE = HOSTING_RESULTS
QUEUE = COMPONENT_QUEUE
LOCK = Path("/run/lock/vps-control-panel-dev.lock")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"}


def command(params):
    if not validate_hosting(params) or params["action"] in {"publish","remove","remove-resume","schema-plan","schema-apply","python-deploy","timezone-plan","timezone-apply","redis-status","redis-smoke","redis-plan","redis-apply","backup-status","backup-active-plan","backup-active-apply","backup-active-restore-plan","backup-active-restore-apply","mariadb-host-status","mariadb-host-plan","mariadb-host-apply","mariadb-tenant-plan","mariadb-tenant-apply"}:
        raise ValueError("invalid single-stage hosting request")
    base = ROOT / "installer/debian"
    if params["action"] in ("dns-zone-configure","dns-zone-enable"):
        mode="configure-envelope" if params["action"]=="dns-zone-configure" else "promote-legacy"
        return ["/usr/bin/python3","-I","-B",str(base/"site_cloudflare_registry.py"),mode,"--confirm"]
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
                         if params["action"] in ("dns-configure","dns-zone-configure") else {"stdin":subprocess.DEVNULL})
        subprocess.run(args, **input_options, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=180, env=ENV)
    finally:
        if lock is not None:
            os.close(lock)


PUBLICATION_STAGES={"reserve","runtime","runtime-capacity","dns","dns-wait","http","http-capacity","ssl","complete"}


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
            or not isinstance(value["status"],str) or value["status"] not in {"pending","failed","review","done"}
            or not isinstance(value["stage"],str) or value["stage"] not in PUBLICATION_STAGES
            or (value["stage"]=="complete")!=(value["status"]=="done")
            or (value["stage"] in {"http-capacity","runtime-capacity"} and value["status"]!="failed")):
        raise ValueError("invalid publication result")
    return value


def removal_command(params,job):
    if not validate_hosting(params) or params["action"] not in {"remove","remove-resume"} or not JOB_ID.fullmatch(job):
        raise ValueError("invalid removal request")
    return ["/usr/bin/python3","-I","-B",str(ROOT/"installer/debian/site_removal.py"),params["action"],
            params["slug"],params["fingerprint"],job,"--confirm","--domain",params["domain"]]


def execute_removal(params,job):
    result=subprocess.run(removal_command(params,job),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,check=False,timeout=180,env=ENV)
    if len(result.stdout)<=4096:
        try:value=json.loads(result.stdout.splitlines()[-1])
        except (ValueError,IndexError,TypeError):value=None
        if result.returncode==0 and value=={"status":"done"}:
            return {"status":"done","stage":"complete"}
        reasons={"inventory","sftp","account","checkpoint","http","renewal","dns","deactivate","quarantine","commit"}
        if (result.returncode!=0 and isinstance(value,dict) and set(value)=={"status","reason"}
                and value["status"]=="review" and isinstance(value["reason"],str) and value["reason"] in reasons):
            return {"status":"review","stage":"remove","reason":value["reason"]}
    # A missing/unknown result never proves completion.
    return {"status":"review","stage":"remove","reason":"unknown"}


def schema_result(value,action):
    """Only sanitized plan counts/digests and completion may leave root."""
    import re
    require_fields={"from","to","sites"}
    if not isinstance(value,dict) or value.get("from")!=5 or value.get("to")!=6 or type(value.get("sites")) is not int or not 0<=value["sites"]<=100:
        raise ValueError("invalid schema result")
    if action=="schema-plan":
        fields=require_fields|{"domains","digest","active_build","rollback_build","approval"}
        if set(value)!=fields or type(value["domains"]) is not int or not 0<=value["domains"]<=1000 or not all(isinstance(value[k],str) and re.fullmatch("[a-f0-9]{64}",value[k]) for k in ("digest","approval")) or not all(type(value[k]) is int for k in ("active_build","rollback_build")) or not 999999>=value["active_build"]>value["rollback_build"]>=192:
            raise ValueError("invalid schema plan")
        return {"status":"done","schema_plan":value}
    if action!="schema-apply" or set(value)!=require_fields|{"status"} or value["status"]!="done":
        raise ValueError("invalid migration result")
    return {"status":"done","schema_migrated":value}


def execute_schema(params,job):
    if not validate_hosting(params) or params["action"] not in {"schema-plan","schema-apply"} or not JOB_ID.fullmatch(job):
        raise ValueError("invalid schema request")
    args=["/usr/bin/python3","-I","-B",str(ROOT/"installer/debian/site_runtime_maintenance.py")]
    if params["action"]=="schema-plan":args+=["plan",job]
    else:args+=["apply",job,params["approval"],"--confirm"]
    call=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                        check=True,timeout=180,env=ENV)
    if len(call.stdout)>4096:raise ValueError("oversized schema result")
    return schema_result(json.loads(call.stdout),params["action"])


def execute_python_deploy(params,job):
    if not validate_hosting(params) or params["action"]!="python-deploy" or not JOB_ID.fullmatch(job):
        raise ValueError("invalid Python deploy request")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_python_inline_deploy import deploy
    raw=base64.b64decode(params["source"],validate=True)
    try:
        value=deploy(params["slug"],params["fingerprint"],job,raw,params["source_sha"],
                     confirm=True,snapshot_confirmed=params["snapshot"])
    except RuntimeError as error:
        # These exact pre-stage refusals occur before any code is written.
        fixed={"aguarde proxima atualizacao QA antes do ensaio":"window",
               "outra operacao pendente":"busy"}.get(str(error))
        if fixed is not None:return {"status":"failed","python_result":fixed}
        raise
    import re
    if (isinstance(value,dict) and set(value)=={"status","code"} and value["status"]=="done"
            and isinstance(value["code"],str) and re.fullmatch(r"[a-f0-9]{64}",value["code"])):
        return {"status":"done","python_result":"deployed"}
    if value=={"status":"rolled_back"}:return {"status":"failed","python_result":"rolled_back"}
    return {"status":"review","python_result":"unknown"}


def execute_timezone(params,job):
    if not validate_hosting(params) or params["action"] not in {"timezone-plan","timezone-apply"} or not JOB_ID.fullmatch(job):
        raise ValueError("invalid timezone request")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_timezone_maintenance import plan,apply,ZONE
    import re
    if params["action"]=="timezone-plan":
        try:value=plan(job)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):return {"status":"failed","timezone_result":"unavailable"}
        if (isinstance(value,dict) and set(value)=={"current","desired","ready","approval"}
                and value["desired"]==ZONE and type(value["ready"]) is bool
                and isinstance(value["current"],str) and 1<=len(value["current"])<=128
                and re.fullmatch(r"[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*",value["current"])
                and all(part not in (".","..") for part in value["current"].split("/"))
                and isinstance(value["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",value["approval"])):
            return {"status":"done","timezone_plan":value}
        return {"status":"failed","timezone_result":"unavailable"}
    try:value=apply(job,params["approval"],confirm=True,snapshot=params["snapshot"])
    except RuntimeError as error:
        fixed={"plano de fuso mudou":"stale","aguarde proxima atualizacao QA antes do ensaio":"window",
               "outra operacao pendente":"busy","manutencao anterior exige revisao":"blocked"}.get(str(error))
        if fixed:return {"status":"failed","timezone_result":fixed}
        raise
    return ({"status":"done","timezone_result":"applied"} if value=={"status":"done","timezone":ZONE}
            else {"status":"review","timezone_result":"unknown"})


def execute_redis_smoke(params,job):
    if not validate_hosting(params) or params["action"] not in {"redis-status","redis-smoke"} or not JOB_ID.fullmatch(job):
        raise ValueError("invalid Redis request")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_redis_ready import check,verify_and_enable
    if params["action"]=="redis-status":
        try:ready=check()
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):return {"status":"review"}
        return {"status":"done","redis_result":"ready" if ready is True else "not-ready"}
    try:value=verify_and_enable(job,confirm=True,snapshot=params["snapshot"])
    except RuntimeError as error:
        fixed={"aguarde proxima atualizacao QA antes do ensaio":"window",
               "outra operacao pendente":"busy","manutencao anterior exige revisao":"blocked",
               "memoria insuficiente para cache Redis":"capacity","insufficient memory headroom":"capacity"}.get(str(error))
        if fixed:return {"status":"failed","redis_result":fixed}
        raise
    return ({"status":"done","redis_result":"ready"} if value=={"status":"done","redis_ready":True}
            else {"status":"review"})


def execute_redis_site(params,job):
    if not validate_hosting(params) or params["action"] not in {"redis-plan","redis-apply"} or not JOB_ID.fullmatch(job):
        raise ValueError("invalid Redis site request")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_redis_maintenance import plan,apply
    import re
    if params["action"]=="redis-plan":
        try:value=plan(params["slug"],params["fingerprint"],params["operation"],job)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
            fixed={"Redis ainda nao homologado":"not-ready","memoria insuficiente para cache Redis":"capacity",
                   "insufficient memory headroom":"capacity","outra operacao pendente":"busy"}.get(str(error),"unavailable")
            return {"status":"failed","redis_result":fixed}
        if (isinstance(value,dict) and set(value)=={"action","site","fingerprint","memory_mib","volatile","approval"}
                and value["action"]==params["operation"] and value["site"]==params["slug"]
                and value["fingerprint"]==params["fingerprint"] and value["memory_mib"]==64
                and value["volatile"] is True and isinstance(value["approval"],str) and re.fullmatch(r"[a-f0-9]{64}",value["approval"])):
            return {"status":"done","redis_plan":value}
        return {"status":"failed","redis_result":"unavailable"}
    try:value=apply(params["slug"],params["fingerprint"],params["operation"],job,params["approval"],
                    confirm=True,snapshot=params["snapshot"])
    except RuntimeError as error:
        fixed={"plano Redis mudou":"stale","Redis ainda nao homologado":"not-ready","memoria insuficiente para cache Redis":"capacity",
               "insufficient memory headroom":"capacity","outra operacao pendente":"busy","manutencao anterior exige revisao":"blocked",
               "aguarde proxima atualizacao QA antes do ensaio":"window"}.get(str(error))
        if fixed:return {"status":"failed","redis_result":fixed}
        raise
    if params["operation"]=="activate" and value=={"status":"done","socket":"/run/vps-redis-"+params["slug"]+"/redis.sock"}:
        return {"status":"done","redis_result":"activated","redis_site":params["slug"]}
    if params["operation"]=="deactivate" and value=={"status":"done"}:
        return {"status":"done","redis_result":"deactivated","redis_site":params["slug"]}
    return {"status":"review"}


def execute_mariadb(params,job):
    actions={"mariadb-host-status","mariadb-host-plan","mariadb-host-apply","mariadb-tenant-plan","mariadb-tenant-apply"}
    if not validate_hosting(params) or params["action"] not in actions or not JOB_ID.fullmatch(job):
        raise ValueError("invalid MariaDB request")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    import re
    from hosting_runtime import total_memory
    from site_optional_database_plan import MARIADB_SOCKET,MARIADB_MEMORY
    # Refuse Lite before querying packages or importing root mutators.
    if total_memory()//1024<1800:return {"status":"failed","mariadb_result":"capacity"}
    from site_mariadb_deadline import budget
    with budget():return execute_mariadb_bounded(params,job,MARIADB_SOCKET,MARIADB_MEMORY)

def execute_mariadb_bounded(params,job,MARIADB_SOCKET,MARIADB_MEMORY):
    import re
    action=params["action"];host=action.startswith("mariadb-host-");planning=action.endswith("-plan")
    if action=="mariadb-host-status":
        from site_redis_maintenance import locked
        from site_optional_database_host_inventory import prove_stock
        from site_mariadb_tenant_maintenance import inventory
        def status(pair):
            if not prove_stock():return {"status":"done","mariadb_result":"not-active"}
            inventory()
            return {"status":"done","mariadb_result":"host-active"}
        try:return locked(job,status)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):return {"status":"review"}
    if host:from site_mariadb_host_maintenance import plan,apply
    else:from site_mariadb_tenant_maintenance import plan,apply
    args=[job] if host else [params["slug"],params["fingerprint"],job]
    if planning:
        try:value=plan(*args)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
            fixed={"perfil Lite incompatível com MariaDB":"capacity","perfil ou memoria insuficiente para MariaDB":"capacity",
                   "insufficient memory headroom":"capacity","preparo original MariaDB não comprovado":"not-ready",
                   "host MariaDB não comprovado":"not-ready","host MariaDB existente exige revisão":"review",
                   "tenant MariaDB existente":"exists","outra operacao pendente":"busy"}.get(str(error),"unavailable")
            return {"status":"failed","mariadb_result":fixed}
        if not isinstance(value,dict) or not isinstance(value.get("approval"),str) or not re.fullmatch(r"[a-f0-9]{64}",value["approval"]):
            return {"status":"failed","mariadb_result":"unavailable"}
        if host and set(value)=={"component","memory_mib","socket","approval"} and value["component"]=="mariadb" and value["memory_mib"]==MARIADB_MEMORY and value["socket"]==MARIADB_SOCKET:
            return {"status":"done","mariadb_plan":{"scope":"host",**value}}
        if (not host and set(value)=={"site","database","user","authentication","approval"}
                and value["site"]==params["slug"] and value["database"]=="vps-"+params["slug"] and value["user"]=="vps-site-"+params["slug"]
                and value["authentication"]=="unix_socket"):
            return {"status":"done","mariadb_plan":{"scope":"tenant","fingerprint":params["fingerprint"],**value}}
        return {"status":"failed","mariadb_result":"unavailable"}
    try:value=apply(*args,params["approval"],confirm=True,snapshot=params["snapshot"])
    except RuntimeError as error:
        fixed={"plano MariaDB mudou":"stale","outra operacao pendente":"busy","manutencao anterior exige revisao":"blocked",
               "perfil Lite incompatível com MariaDB":"capacity","perfil ou memoria insuficiente para MariaDB":"capacity",
               "insufficient memory headroom":"capacity","preparo original MariaDB não comprovado":"not-ready",
               "aguarde proxima atualizacao QA antes do ensaio":"window"}.get(str(error))
        if fixed:return {"status":"failed","mariadb_result":fixed}
        raise
    if host and isinstance(value,dict) and set(value)=={"version","status","baseline"} and value["version"]==1 and value["status"]=="active":
        # Baseline and raw SQL objects remain root private.
        return {"status":"done","mariadb_result":"host-active"}
    if (not host and isinstance(value,dict) and value.get("slug")==params["slug"] and value.get("database")=="vps-"+params["slug"]
            and value.get("user")=="vps-site-"+params["slug"]):
        return {"status":"done","mariadb_result":"tenant-created","mariadb_site":params["slug"]}
    return {"status":"review"}


def execute_backup_status(params,job):
    if params!={"action":"backup-status"} or not JOB_ID.fullmatch(job):raise ValueError("invalid backup status request")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_panel_backup_status import status
    try:value=status()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):return {"status":"review"}
    if (not isinstance(value,dict) or set(value)!={"status","timer_ready","count","latest_at","latest_bytes","last_service_at"}
            or value["status"] not in {"unknown","not-installed","running","review","recent","stale","service-query","timer-query","archive-inventory","archive-directory","archive-intermediate","archive-unknown-entry","archive-unknown-entry-recent","archive-unknown-entry-stale","archive-metadata","archive-time","archive-retention"}
            or type(value["timer_ready"]) is not bool or type(value["count"]) is not int or not 0<=value["count"]<=7
            or any(v is not None and (type(v) is not int or v<=0) for v in (value["latest_at"],value["latest_bytes"],value["last_service_at"]))):
        return {"status":"review"}
    return {"status":"done","backup_status":value}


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


def publish_site_status(params,job,stage,status):
    root=STATE/"publication-status"
    base=STATE.lstat()
    if not stat.S_ISDIR(base.st_mode) or base.st_uid!=os.geteuid() or base.st_gid!=os.getegid() or stat.S_IMODE(base.st_mode)!=0o750:
        raise ValueError("unsafe publication state directory")
    try:root.mkdir(mode=0o750)
    except FileExistsError:pass
    else:root.chmod(0o750)
    info=root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:
        raise ValueError("unsafe publication status directory")
    value={"slug":params["slug"],"fingerprint":params["fingerprint"],"job":job,"stage":stage,"status":status,"updated_at":int(time.time())}
    if not validate_hosting(params) or params["action"] not in {"publish","remove","remove-resume"} or publication_metadata(value,params["slug"],int(time.time())) is None:
        raise ValueError("invalid status projection")
    target=root/(params["slug"]+".json")
    if os.path.lexists(target):read_result(target)
    publish(target,value)


def process(path, uid, parsed=None):
    job = path.name.removesuffix(".hosting-request")
    if not JOB_ID.fullmatch(job):raise ValueError("invalid job id")
    result=STATE/(job+".json")
    value={"status":"failed"};params=None;continuation=False;stage="starting"
    try:
        if os.path.lexists(result):
            previous=read_result(result)
            if previous.get("status")!="running":
                path.unlink(missing_ok=True);return
            if previous.get("continuation") is not True:
                # Root-owned marker contains the projection identity if this
                # was a publication. Do not run an interrupted mutation again.
                if previous.get("action")=="publish":
                    candidate={key:previous.get(key) for key in ("slug","fingerprint","retry","action")}
                    if validate_hosting(candidate):publish_site_status(candidate,job,previous.get("stage","starting"),"review")
                if previous.get("action") in {"remove","remove-resume"}:
                    candidate={key:previous.get(key) for key in ("slug","fingerprint","domain","action")}
                    if validate_hosting(candidate):publish_site_status(candidate,job,"remove","review")
                publish(result,{"status":"review"});path.unlink(missing_ok=True);return
            params=parsed if parsed is not None else read_request(path,uid,validate_hosting,ttl=1800)
            stage=previous.get("stage")
            if params["action"]!="publish" or not isinstance(stage,str) or stage not in PUBLICATION_STAGES-{"complete"} or previous!=continuation_value(params,stage):
                raise ValueError("publication continuation mismatch")
            continuation=True
        else:params=parsed if parsed is not None else read_request(path,uid,validate_hosting)
        if destination(params)=="backup":return
        # Clear the continuation marker BEFORE each mutation. A crash cannot
        # cause the worker to repeat an unknown side effect.
        if params["action"]=="publish":
            marker={"status":"running","continuation":False,"stage":stage,**params}
            publish(result,marker)
            publish_site_status(params,job,stage,"running")
            value=run_publication(params,job,continuation=continuation)
            if value["status"]=="pending":
                publish_site_status(params,job,value["stage"],"running")
                publish(result,continuation_value(params,value["stage"]))
                print("hosting job",job,"pending",value["stage"],flush=True)
                return  # same validated queue request continues on next timer
        elif params["action"] in {"remove","remove-resume"}:
            stage="remove"
            publish(result,{"status":"running",**params})
            publish_site_status(params,job,stage,"running")
            value=execute_removal(params,job)
        elif params["action"]=="php-profile":
            from site_log_migration_runtime import resize
            publish(result,{"status":"running"})
            if not resize(params["slug"],params["fingerprint"],params["workers"]):raise RuntimeError("PHP profile not applied")
            value={"status":"done"}
        elif params["action"]=="logs-enable":
            from site_log_migration_runtime import enable
            publish(result,{"status":"running"})
            if not enable(params["slug"],params["fingerprint"]):raise RuntimeError("logs not enabled")
            value={"status":"done"}
        elif params["action"]=="python-deploy":
            # Never persist the source in group-readable results.
            publish(result,{"status":"running","action":"python-deploy"});value=execute_python_deploy(params,job)
        elif params["action"] in {"backup-site-init-plan","backup-site-init-apply"}:
            from site_backup_worker import execute_setup
            publish(result,{"status":"running","action":params["action"]})
            try:value=execute_setup(params,job,"initialize")
            except (OSError,ValueError,RuntimeError):
                value={"status":"failed" if params["action"].endswith("-plan") else "review"}
        elif params["action"]=="backup-status":
            publish(result,{"status":"running"});value=execute_backup_status(params,job)
        elif params["action"] in {"mariadb-host-status","mariadb-host-plan","mariadb-host-apply","mariadb-tenant-plan","mariadb-tenant-apply"}:
            publish(result,{"status":"running"});value=execute_mariadb(params,job)
        elif params["action"] in {"redis-plan","redis-apply"}:
            publish(result,{"status":"running"});value=execute_redis_site(params,job)
        elif params["action"] in {"redis-status","redis-smoke"}:
            publish(result,{"status":"running"});value=execute_redis_smoke(params,job)
        elif params["action"] in {"timezone-plan","timezone-apply"}:
            publish(result,{"status":"running"});value=execute_timezone(params,job)
        elif params["action"] in {"schema-plan","schema-apply"}:
            publish(result,{"status":"running"});value=execute_schema(params,job)
        else:
            publish(result,{"status":"running"})
            execute(params);value={"status":"done"}
            if params["action"] in ("dns-zone-configure","dns-zone-enable","dns-configure"):refresh_zones()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        if os.path.lexists(result):value={"status":"review"}
        print("hosting job",job,type(exc).__name__,flush=True)
    if params is not None and params.get("action") in {"publish","remove","remove-resume"}:
        try:publish_site_status(params,job,value.get("stage",stage),value["status"])
        except (OSError,ValueError,RuntimeError):value={"status":"review"}
    publish(result,value);path.unlink(missing_ok=True)
    print("hosting job",job,value["status"],flush=True)


def refresh_zones():
    """Safe projection of root registry, no provider calls or token reads."""
    try:
        command=["/usr/bin/python3","-I","-B",str(ROOT/"installer/debian/site_cloudflare_registry.py"),"summary","--confirm"]
        call=subprocess.run(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=8,env=ENV)
        if len(call.stdout)>32768:raise ValueError("zone summary too large")
        value=zone_metadata(json.loads(call.stdout))
        if value is None:raise ValueError("invalid zone list")
        root=STATE/"zone-status"
        try:root.mkdir(mode=0o750)
        except FileExistsError:pass
        else:root.chmod(0o750)
        info=root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_gid!=os.getegid() or stat.S_IMODE(info.st_mode)!=0o750:
            raise ValueError("unsafe zone status directory")
        path=root/"registry.json"
        if os.path.lexists(path):
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd) as file:
                info=os.fstat(file.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_gid!=os.getegid() or info.st_nlink!=1
                        or stat.S_IMODE(info.st_mode)!=0o640 or info.st_size>32768):raise ValueError("unsafe zone status")
                if json.load(file)==value:return
        publish(path,value)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        # A busy maintenance lock must not interrupt independent hosting jobs.
        # Do not claim any permission change when refresh is not possible.
        return


def main():
    if os.geteuid() != 0 or Path("/proc/1/comm").read_text().strip() != "systemd":
        raise RuntimeError("requires root and systemd")
    agent = pwd.getpwnam("vps-control-agent")
    info = STATE.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_gid != agent.pw_gid
            or info.st_mode & 0o027):
        raise RuntimeError("unsafe holding directory")
    refresh_zones()
    if not QUEUE.exists():
        from active_backup_dispatch import recover_pending
        with exclusive() as acquired:
            if acquired and not recover_pending(STATE,QUEUE,agent.pw_uid,read_result):
                from site_log_migration_runtime import recover_all
                try:recover_all()
                except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):print("logs recovery review",flush=True)
        return
    info = QUEUE.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != agent.pw_uid or info.st_mode & 0o077):
        raise RuntimeError("unsafe queue")
    with exclusive() as acquired:
        if not acquired:return
        from active_backup_dispatch import recover_pending,active_prior,process as process_active,ACTIONS
        if recover_pending(STATE,QUEUE,agent.pw_uid,read_result):return
        from site_log_migration_runtime import recover_all
        try:
            if recover_all():return
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
            print("logs recovery review",flush=True);return
        # Result expiration shares the same lock as both writers.
        for path in STATE.glob("*.json"):
            info=path.lstat()
            if (JOB_ID.fullmatch(path.stem) and stat.S_ISREG(info.st_mode) and info.st_uid==0
                    and time.time()-info.st_mtime>86400
                    and not (QUEUE/(path.stem+".hosting-request")).exists()):
                try:
                    if read_result(path).get("status") in ("done","failed"):path.unlink()
                except (OSError,ValueError,RuntimeError):continue
        if len(list(STATE.glob("*.json")))>=100:return
        jobs=sorted(p for p in QUEUE.glob("*.hosting-request") if JOB_ID.fullmatch(p.name.removesuffix(".hosting-request")))
        if not jobs:return
        path=jobs[0];job=path.name.removesuffix(".hosting-request");result=STATE/(job+".json")
        try:
            prior=read_result(result) if os.path.lexists(result) else None
        except (OSError,ValueError,RuntimeError):return  # preserve unsafe root marker
        if active_prior(prior):
            # A replacement or stale queue entry with an old active marker
            # is preserved for review, never dispatched by ordinary worker.
            return
        try:
            ttl=1800 if prior is not None and prior.get("continuation") is True else 900
            parsed=read_request(path,agent.pw_uid,validate_hosting,ttl=ttl)
        except (OSError,ValueError,RuntimeError):
            # Never reread malformed/expired request and dispatch a possible
            # replacement. This path cannot perform a site mutation.
            if prior is None:publish(result,{"status":"failed"})
            elif prior.get("status")=="running":publish(result,{"status":"review"})
            path.unlink(missing_ok=True);return
        if destination(parsed)=="backup":return
        if parsed["action"] in ACTIONS:
            process_active(path,agent.pw_uid,result,parsed)
        else:process(path,agent.pw_uid,parsed)



if __name__ == "__main__":
    main()
