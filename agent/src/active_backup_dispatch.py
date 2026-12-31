"""Root hosting queue adapter for active PHP backups; no replay on interruption."""
import os,re,sys
from pathlib import Path
from hosting_request_receipt import read_exact,retire
from site_data_worker import publish
from server import validate_hosting,JOB_ID
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"installer/debian"))
from site_backup_active_request import REQUESTS,result_contract,queue_proof,receipts,RESTORE_ACTIONS
from site_backup_active_launcher import launch,recover_interrupted
from site_backup_setup import RETIRED
from site_hosting_tls_transaction import read_record
from site_backup_maintenance import exact_folder
ACTIONS={"backup-active-plan","backup-active-apply"}|RESTORE_ACTIONS

def projection(params,value):
    result_contract(params,value)
    if params["action"] in RESTORE_ACTIONS:
        if params["action"].endswith("-plan"):
            return {"status":"done","site_backup_active_restore_plan":{**value,"fingerprint":params["fingerprint"]}}
        return {"status":"done","site_backup_result":"restored" if value["status"]=="done" else "restore-rolled-back",
                "site_backup_site":params["slug"],"archive_id":value["archive_id"],"originals_preserved":True}
    if params["action"]=="backup-active-plan":
        return {"status":"done","site_backup_active_plan":{**value,"fingerprint":params["fingerprint"]}}
    return {"status":"done","site_backup_result":"created","site_backup_site":params["slug"],
            "archive_id":value["archive_id"],"files":value["files"],"bytes":value["bytes"]}

def receipt_for(job):
    path=REQUESTS/(job+".json")
    if not os.path.lexists(path):return None
    exact_folder(REQUESTS,0o700);value=read_record(path)
    if value.get("job")!=job or value.get("version")!=1 or value.get("request",{}).get("action") not in ACTIONS:
        raise ValueError("active receipt differs")
    return value

def active_prior(prior):return isinstance(prior,dict) and prior.get("action") in ACTIONS and prior.get("status") in ("running","review","done","failed")

def finish(path,result,value,q,*,params):
    # Keep the root marker's action when retirement cannot be proved.
    publish(result,{**value,"action":params["action"]})
    try:retire(path,q,RETIRED)
    except (OSError,RuntimeError,ValueError):publish(result,{"status":"review","action":params["action"]})

def process(path,uid,result,parsed,*,runner=launch):
    job=path.name.removesuffix(".hosting-request")
    if not JOB_ID.fullmatch(job) or parsed.get("action") not in ACTIONS or not validate_hosting(parsed):
        raise ValueError("active request invalid")
    if os.path.lexists(result):raise ValueError("active request already started")
    params,q=read_exact(path,uid,validate_hosting)
    if params!=parsed:raise ValueError("active request changed before launch")
    publish(result,{"status":"running","action":params["action"]})
    try:value=projection(params,runner(params,job,q))
    except (OSError,RuntimeError,ValueError):
        row=receipt_for(job)
        if row is not None and row.get("phase") in ("prepared","running","review"):
            # Leave the job and protected marker intact until independent
            # recovery proves the original publication. Never repeat capture.
            return "recovery-pending"
        value={"status":"failed" if params["action"].endswith("-plan") else "review"}
    finish(path,result,value,q,params=params)
    return "done"

def recover_pending(state,queue,uid,read_result,*,recover=recover_interrupted):
    """Run before any new dispatch, including if the original queue vanished."""
    if not os.path.lexists(REQUESTS):return False
    for row in receipts(root=REQUESTS):
        job=row["job"];params=row["request"];phase=row["phase"]
        result=state/(job+".json");path=queue/(job+".hosting-request")
        prior=read_result(result) if os.path.lexists(result) else None
        pending=phase in ("prepared","running","review")
        if not pending and not (active_prior(prior) and prior["status"]=="running"):continue
        if prior is not None and not active_prior(prior):raise ValueError("active result marker differs")
        exact=None
        try:
            current,q=read_exact(path,uid,validate_hosting,ttl=86400)
            if current==params and queue_proof(q)==queue_proof(row["queue"]):exact=q
        except (ValueError,OSError,RuntimeError):pass
        try:
            outcome=recover(job,exact)
        except (ValueError,OSError,RuntimeError):
            publish(result,{"status":"review","action":params["action"]})
            return True  # original restoration pending; no other mutation
        value=projection(params,outcome["result"]) if outcome["status"]=="done" and exact is not None else {"status":"review"}
        if exact is None:
            publish(result,{"status":"review","action":params["action"]})
            # An unrelated replacement is never retired, even after the
            # old publication recovered successfully.
        else:finish(path,result,value,exact,params=params)
        return True
    return False
