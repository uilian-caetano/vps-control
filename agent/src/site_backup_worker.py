"""Dedicated hosting queue consumer for reserved site backup.

No public endpoints, unit activation or account creation in this candidate.
Only fixed plan/apply actions, exact job marker, separate no-swap worker and
shared dispatch lock. Result is bounded metadata, never a key or path.
"""
import json,os,pwd,re,stat,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from hosting_dispatch import exclusive,destination
from hosting_request_receipt import read_exact,retire
from server import JOB_ID,validate_hosting,HOSTING_RESULTS
from site_data_worker import QUEUE
ROOT=Path(__file__).resolve().parents[2]
STATE=HOSTING_RESULTS
RETIRED=Path("/var/lib/vps-control-hosting/site-backup-retired")
SHA=re.compile(r"[a-f0-9]{64}\Z")

def checked_folder(path,uid,gid,mode,*,alternate_gid=None):
    i=path.lstat()
    gids=(gid,) if alternate_gid is None else (gid,alternate_gid)
    if (path.resolve()!=path or not stat.S_ISDIR(i.st_mode) or i.st_uid!=uid or i.st_gid not in gids
        or stat.S_IMODE(i.st_mode)!=mode):raise ValueError("unsafe backup queue directory")

def publish(path,value,gid):
    if (not JOB_ID.fullmatch(path.stem) and path.name!="site-backup-ready.json") or path.parent!=STATE:
        raise ValueError("invalid result path")
    data=json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii")
    if not 0<len(data)<=4096:raise ValueError("invalid result size")
    with tempfile.NamedTemporaryFile(dir=STATE,delete=False) as target:
        name=Path(target.name)
        try:
            target.write(data);target.flush()
            os.fchown(target.fileno(),0,gid);os.fchmod(target.fileno(),0o640);os.fsync(target.fileno())
            os.replace(name,path)
        finally:
            if name.exists():name.unlink()
    fd=os.open(STATE,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)

def previous(path,gid):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as source:
        i=os.fstat(source.fileno())
        if not (stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_gid==gid and i.st_nlink==1
                and stat.S_IMODE(i.st_mode)==0o640 and 0<i.st_size<=4096):raise ValueError("invalid previous backup result")
        raw=source.read(4097)
    value=json.loads(raw)
    if type(value) is not dict or value.get("status") not in ("running","done","failed","review"):
        raise ValueError("invalid previous backup result")
    return value

def execute_setup(params,job,operation):
    expected={"backup-site-init-plan","backup-site-init-apply"} if operation=="initialize" else {"backup-site-key-plan","backup-site-key-apply"}
    if not validate_hosting(params) or params["action"] not in expected or not JOB_ID.fullmatch(job):
        raise ValueError("invalid backup setup action")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_backup_setup import plan,apply
    args=(params["slug"],params["fingerprint"],job,operation)
    if params["action"].endswith("-plan"):
        value=plan(*args)
        if (type(value) is not dict or set(value)!={"site","operation","approval"}
            or value["site"]!=params["slug"] or value["operation"]!=operation
            or type(value["approval"]) is not str or not SHA.fullmatch(value["approval"])):
            raise ValueError("invalid setup plan")
        return {"status":"done","site_backup_setup_plan":{**value,"fingerprint":params["fingerprint"]}}
    value=apply(*args,params["approval"],confirmed=True,snapshot=params["snapshot"])
    if value!={"site":params["slug"],"operation":operation,"status":"done"}:raise ValueError("invalid setup receipt")
    return {"status":"done","site_backup_result":"initialized" if operation=="initialize" else "key-created","site_backup_site":params["slug"]}

def execute(params,job):
    if not validate_hosting(params) or destination(params)!="backup" or not JOB_ID.fullmatch(job):
        raise ValueError("invalid backup action")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    if params["action"] in {"backup-site-key-plan","backup-site-key-apply"}:return execute_setup(params,job,"key")
    if params["action"] in {"backup-site-list","backup-site-verify-plan","backup-site-verify-apply"}:
        from site_backup_verify_archive import list_archives,verify_plan,verify_apply
        from site_backup_transaction import MAX_BACKUP_HISTORY
        if params["action"]=="backup-site-list":
            value=list_archives(params["slug"],params["fingerprint"],job)
            if (type(value) is not dict or set(value)!={"status","archives","verified_content","history_remaining"} or value["status"]!="recorded"
                or value["verified_content"] is not False or type(value["history_remaining"]) is not int
                or not 0<=value["history_remaining"]<=MAX_BACKUP_HISTORY or type(value["archives"]) is not list
                or len(value["archives"])>MAX_BACKUP_HISTORY-value["history_remaining"]):
                raise ValueError("invalid archive inventory")
            for row in value["archives"]:
                if (type(row) is not dict or set(row)!={"archive_id","files","bytes","encrypted_bytes","recorded_at"}
                    or not isinstance(row["archive_id"],str) or not SHA.fullmatch(row["archive_id"])
                    or any(type(row[k]) is not int or row[k]<0 for k in ("files","bytes","encrypted_bytes","recorded_at"))
                    or row["files"]>4096 or row["bytes"]>33554432 or row["encrypted_bytes"]>276824064 or row["recorded_at"]<=0):
                    raise ValueError("invalid archive metadata")
            offset=params["offset"];page=value["archives"][offset:offset+10]
            return {"status":"done","site_backup_inventory":{"site":params["slug"],"archives":page,
                "offset":offset,"next":offset+10 if offset+10<len(value["archives"]) else None,"verified_content":False,
                "history_remaining":value["history_remaining"]}}
        args=(params["slug"],params["fingerprint"],params["archive_id"],job)
        if params["action"]=="backup-site-verify-plan":
            value=verify_plan(*args)
            if (type(value) is not dict or set(value)!={"site","archive_id","approval"} or value["site"]!=params["slug"]
                or value["archive_id"]!=params["archive_id"] or not isinstance(value["approval"],str) or not SHA.fullmatch(value["approval"])):
                raise ValueError("invalid verification plan")
            return {"status":"done","site_backup_verify_plan":{**value,"fingerprint":params["fingerprint"]}}
        value=verify_apply(*args,params["approval"],confirmed=True,snapshot=params["snapshot"])
        if value!={"status":"verified","site":params["slug"],"archive_id":params["archive_id"],"live_unchanged":True}:
            raise ValueError("invalid rehearsal receipt")
        return {"status":"done","site_backup_result":"verified","site_backup_site":params["slug"],
                "archive_id":params["archive_id"],"live_unchanged":True}
    from site_backup_maintenance import backup_plan,backup_apply
    args=(params["slug"],params["fingerprint"],params["admitted_bytes"],job)
    if params["action"]=="backup-site-plan":
        value=backup_plan(*args,dedicated=True)
        if (type(value) is not dict or set(value)!={"site","admitted_bytes","approval"}
            or value["site"]!=params["slug"] or value["admitted_bytes"]!=params["admitted_bytes"]
            or type(value["approval"]) is not str or not SHA.fullmatch(value["approval"])):
            raise ValueError("invalid site backup plan")
        return {"status":"done","site_backup_plan":{**value,"fingerprint":params["fingerprint"]}}
    value=backup_apply(*args,params["approval"],confirmed=True,snapshot=params["snapshot"],dedicated=True)
    if (type(value) is not dict or set(value)!={"site","archive_id","cipher_sha256","manifest_sha256","files","bytes"}
        or type(value["site"]) is not dict or value["site"].get("slug")!=params["slug"]
        or any(type(value[k]) is not str or not SHA.fullmatch(value[k]) for k in ("archive_id","cipher_sha256","manifest_sha256"))
        or type(value["files"]) is not int or not 0<=value["files"]<=4096
        or type(value["bytes"]) is not int or not 0<=value["bytes"]<=params["admitted_bytes"]):
        raise ValueError("invalid site backup receipt")
    return {"status":"done","site_backup_result":"created","site_backup_site":params["slug"],
            "archive_id":value["archive_id"],"files":value["files"],"bytes":value["bytes"]}

def execute_restore(params,job,queue_receipt):
    if not validate_hosting(params) or params["action"] not in {"backup-site-restore-plan","backup-site-restore-apply"}:
        raise ValueError("invalid restore action")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_backup_restore_launcher import launch
    value=launch(params,job,queue_receipt)
    if params["action"]=="backup-site-restore-plan":
        if (type(value) is not dict or set(value)!={"site","archive_id","approval"} or value["site"]!=params["slug"]
                or value["archive_id"]!=params["archive_id"] or not isinstance(value["approval"],str) or not SHA.fullmatch(value["approval"])):
            raise ValueError("invalid restoration plan")
        return {"status":"done","site_backup_restore_plan":{**value,"fingerprint":params["fingerprint"]}}
    if (type(value) is not dict or set(value)!={"status","site","archive_id","originals_preserved"} or value["status"] not in {"done","rolled_back"}
            or value["site"]!=params["slug"] or value["archive_id"]!=params["archive_id"] or value["originals_preserved"] is not True):
        raise ValueError("invalid restoration receipt")
    return {"status":"done","site_backup_result":"restored" if value["status"]=="done" else "restore-rolled-back",
            "site_backup_site":params["slug"],"archive_id":params["archive_id"],"originals_preserved":True}

def process(path,params,receipt,group,*,runner=execute,restore_runner=execute_restore):
    job=path.name.removesuffix(".hosting-request")
    if not JOB_ID.fullmatch(job) or not validate_hosting(params) or destination(params)!="backup":
        raise ValueError("invalid dedicated job")
    result=STATE/(job+".json")
    if os.path.lexists(result):
        prior=previous(result,group)
        if prior["status"]=="running":publish(result,{"status":"review"},group)
    else:
        publish(result,{"status":"running","action":params["action"]},group)
        try:v=restore_runner(params,job,receipt) if params["action"] in {"backup-site-restore-plan","backup-site-restore-apply"} else runner(params,job)
        except (OSError,ValueError,RuntimeError):
            v={"status":"failed" if (params["action"].endswith("-plan") or params["action"]=="backup-site-list") else "review"}
        publish(result,v,group)
    try:retire(path,receipt,RETIRED)
    except (OSError,ValueError):
        # Operation may be complete, but never replay or delete replacement.
        publish(result,{"status":"review"},group)
        return
    print("dedicated backup job",job,previous(result,group)["status"],flush=True)

def refresh_ready(group):
    """Root projection of setup metadata only; no key/ciphertext reads."""
    from site_backup_setup import BASE,STORE,HISTORY,ARCHIVES,KEYS,SETUP,RETIRED,LEGACY,account_absent,check_history
    from site_backup_keyring import cipher_account
    from site_backup_quiescence import require_only_uid_process
    from site_backup_maintenance import exact_folder
    build=(ROOT/"BUILD").read_text().strip()
    if not re.fullmatch(r"[0-9]{6}",build):raise ValueError("invalid backup release")
    status="review";reason="storage-base"
    try:
        exact_folder(BASE,0o700)
        from site_backup_active_request import pending
        from site_log_migration import pending as logs_pending
        reason="active-recovery"
        if pending():raise ValueError("active site recovery pending")
        reason="log-recovery"
        if logs_pending():raise ValueError("log migration recovery pending")
        reason="legacy-layout"
        if any(os.path.lexists(path) for path in LEGACY):raise ValueError("legacy backup state")
        folders=(STORE,HISTORY,ARCHIVES,KEYS,SETUP,RETIRED)
        reason="partial-setup"
        if all(not os.path.lexists(path) for path in folders) and account_absent():
            status="not-prepared";reason="not-prepared"
        else:
            for path in folders:exact_folder(path,0o700)
            reason="cipher-account"
            uid,_=cipher_account({"uid":0});require_only_uid_process(uid)
            reason="setup-journal";check_history()
            status="prepared";reason="ready"
    except (OSError,ValueError,RuntimeError,KeyError):pass
    publish(STATE/"site-backup-ready.json",{"build":build,"status":status,"reason":reason,"checked_at":int(time.time())},group)
    return status

def main():
    if os.geteuid()!=0 or Path("/proc/1/comm").read_text().strip()!="systemd":raise RuntimeError("requires systemd and root")
    sys.path.insert(0,str(ROOT/"installer/debian"))
    from site_backup_cgroup import prove,stage_identity
    # Never fall back to ordinary host-memory path.
    status=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    if not (os.getresuid()==os.getresgid()==(0,0,0) and status["NoNewPrivs"].strip()=="1"
        and all(int(status[k],16)==0xe3 for k in ("CapEff","CapPrm","CapBnd"))
        and all(int(status[k],16)==0 for k in ("CapInh","CapAmb"))):
        raise RuntimeError("dedicated coordinator identity diverged")
    prove();stage_identity()
    account=pwd.getpwnam("vps-control-agent")
    if not STATE.exists():return
    checked_folder(STATE,0,account.pw_gid,0o750)
    refresh_ready(account.pw_gid)
    if not QUEUE.exists():return
    checked_folder(QUEUE,account.pw_uid,account.pw_gid,0o700)
    with exclusive() as acquired:
        if not acquired:return
        from site_backup_active_request import pending
        from site_log_migration import pending as logs_pending
        if pending() or logs_pending():return
        jobs=sorted(p for p in QUEUE.glob("*.hosting-request") if JOB_ID.fullmatch(p.name.removesuffix(".hosting-request")))
        if not jobs:return
        path=jobs[0]
        try:params,receipt=read_exact(path,account.pw_uid,validate_hosting)
        except (OSError,ValueError):return  # ordinary worker owns malformed/expired jobs
        if destination(params)!="backup":return
        # The ordinary setup worker runs as root:vps-control-agent and
        # creates this directory with mode 0700. The dedicated worker is
        # root:root; either exact creation group is valid, but no group
        # gets access, no arbitrary GID is accepted and ownership stays root.
        checked_folder(RETIRED,0,0,0o700,alternate_gid=account.pw_gid)
        process(path,params,receipt,account.pw_gid)
if __name__=="__main__":main()
