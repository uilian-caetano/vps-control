"""Actual native Certbot lock parent in disposable hosting-worker unit.
Only fixture queue/store and child entrypoint substituted. No public network.
"""
import json,os,pwd,sys,uuid,urllib.request,urllib.error,subprocess,time
from pathlib import Path
from unittest.mock import patch
APP=Path("/opt/vps-control-panel");sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
import site_backup_active_launcher as launcher
from site_backup_active_request import prepare,contract,pending
from site_backup_active_unit import arguments
from site_hosting_transaction import require
from site_removal_renewal import certbot_locks
from site_backup_active_locks import collect as native_locks
from site_hosting_tls_transaction import read_record
from site_data_worker import publish
from hosting_worker import read_result
import active_backup_dispatch as dispatch_module
import site_backup_active_request as active_request
import release_compatibility
sys.path.insert(0,str(APP/"tests"))
from site_backup_systemd_active_runtime_smoke import fixture_source
from hosting_request_receipt import read_exact
from hosting_dispatch import exclusive
BASE=Path("/var/lib/cdns-active-fixture");STORE=BASE/"store";QUEUE=BASE/"queue";REQUESTS=STORE/"active-requests"
def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable only")
    slug="activefixture";agent=pwd.getpwnam("vps-control-agent")
    def fixture_args(slug,job):
        args=arguments(slug,job)
        args=[a.replace("/var/lib/vps-control-hosting/site-backups",str(BASE)) if a.startswith("--property=ReadWritePaths=") else a for a in args]
        args[-3]=str(APP/"tests/site_backup_systemd_active_runtime_smoke.py")
        args.insert(1,"--setenv=VPS_CONTROL_CI_DISPOSABLE=1")
        return args
    def fixture_prepare(params,job,q,native):return prepare(params,job,q,native,root=REQUESTS)
    def dispatch(params):
        job=str(uuid.uuid4());path=QUEUE/(job+".hosting-request")
        with path.open("x") as f:json.dump(params,f)
        path.chmod(0o600);os.chown(path,agent.pw_uid,agent.pw_gid)
        parsed,q=read_exact(path,agent.pw_uid,lambda p:bool(contract(p)))
        with exclusive(BASE/"dispatch.lock") as acquired:
            require(acquired,"dispatch lock unavailable")
            with patch.multiple(launcher,prepare=fixture_prepare,arguments=fixture_args,
                                recover=lambda *_:False):
                result=launcher.launch(parsed,job,q)
        path.unlink();return result
    params={"action":"backup-active-plan","slug":slug,"fingerprint":"b"*64,"admitted_bytes":1048576}
    plan=dispatch(params);outcome=dispatch({**params,"action":"backup-active-apply","approval":plan["approval"],"snapshot":True,"downtime":True})
    require(outcome["files"]==2,"active archive not proved")
    req=urllib.request.Request("http://127.0.0.1/",headers={"Host":"activefixture.example.net"})
    def resumed():
        # Reload returns before the graceful Nginx worker handoff finishes.
        # Only the exact managed maintenance response may be retried; any
        # unexpected HTTP error or content continues to fail the fixture.
        deadline=time.monotonic()+15
        while True:
            try:
                with urllib.request.urlopen(req,timeout=3) as r:
                    require(r.status==200 and r.read(128)==b"active fixture","PHP response differs")
                return
            except urllib.error.HTTPError as e:
                require(e.code==503 and e.headers.get("X-CDNS-Maintenance")==slug
                        and e.headers.get("Retry-After")=="60" and time.monotonic()<deadline,
                        "PHP did not resume after maintenance")
                time.sleep(.25)
    resumed()
    print("OK active fixture resumed PHP request through actual parent/native lock handoff.",flush=True)
    # The exact child is forced to exit AFTER maintenance is served, before
    # capture. Simulate the parent interruption by releasing its native locks
    # without collecting/recovering, and replace the original queue inode.
    params={**params,"action":"backup-active-apply","approval":plan["approval"],"snapshot":True,"downtime":True}
    job=str(uuid.uuid4());path=QUEUE/(job+".hosting-request");state=BASE/"results";state.mkdir(mode=0o750)
    result_path=state/(job+".json")
    def request():
        with path.open("x") as f:json.dump(params,f)
        path.chmod(0o600);os.chown(path,agent.pw_uid,agent.pw_gid)
        return read_exact(path,agent.pw_uid,lambda p:bool(contract(p)))[1]
    old=request();publish(result_path,{"status":"running","action":params["action"]})
    archive_before=set((STORE/"archives").iterdir())
    with exclusive(BASE/"dispatch.lock") as acquired:
        require(acquired,"dispatch lock unavailable")
        with certbot_locks():
            prepare(params,job,old,native_locks(),root=REQUESTS)
            args=fixture_args(slug,job);args.insert(1,"--setenv=CDNS_FIXTURE_INTERRUPT=after-pause")
            child=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=265)
            require(child.returncode!=0 and launcher.child_stopped(),"forced child exit not proven")
    require(pending(root=REQUESTS) and read_record(REQUESTS/(job+".json"))["phase"]=="running","pending protected receipt missing")
    # The child already proved the exact 503 before exiting. A stale
    # graceful Nginx worker can still briefly return 502 while FPM is down.
    # Require eventual exact managed 503; never accept 502 as proof.
    deadline=time.monotonic()+8
    while True:
        try:
            with urllib.request.urlopen(req,timeout=3):raise RuntimeError("site not paused")
        except urllib.error.HTTPError as e:
            if e.code==503:
                require(e.headers.get("X-CDNS-Maintenance")==slug and e.headers.get("Retry-After")=="60","exact maintenance not proved")
                break
            require(e.code==502 and time.monotonic()<deadline,"exact maintenance not proved")
            time.sleep(.25)
    path.unlink();replacement=request();require(replacement!=old,"replacement not distinct")
    source,_,_=fixture_source(slug)
    with exclusive(BASE/"dispatch.lock") as acquired:
        require(acquired,"recovery dispatch lock unavailable")
        with patch.multiple(launcher,HISTORY=STORE/"jobs",source_material=source),patch.object(active_request,"REQUESTS",REQUESTS),patch.object(dispatch_module,"REQUESTS",REQUESTS),patch.object(release_compatibility,"compatible_pair",lambda _:{"fixture":"approved disposable pair"}):
            require(dispatch_module.recover_pending(state,QUEUE,agent.pw_uid,read_result),"protected pending receipt not recovered")
            require(not dispatch_module.recover_pending(state,QUEUE,agent.pw_uid,read_result),"recovery replayed")
    require(read_result(result_path)["status"]=="review" and not pending(root=REQUESTS),"recovered status differs")
    require(read_exact(path,agent.pw_uid,lambda p:bool(contract(p)))[1]==replacement,"replacement queue altered")
    require(set((STORE/"archives").iterdir())==archive_before,"unexpected archive published")
    resumed()
    print("OK real forced active child exit, protected receipt recovery after queue inode replacement, original PHP restored, no replay or archive publication.",flush=True)
    # This fixture deliberately leaves a quiescing journal for administrative
    # review. Prove the real inventory refuses it. To exercise the independent
    # successful active-restore fixture afterwards, quarantine only this exact
    # synthetic journal OUTSIDE its disposable history, preserving its bytes.
    from site_backup_inventory import inspected
    from site_backup_maintenance import exact_folder
    from site_backup_transaction import digest
    from site_hosting_transaction import TransactionError
    compact=job.replace("-","");history=STORE/"jobs";folder=history/compact
    identity=fixture_source(slug)[2]
    record=read_record(folder/"transaction.json")
    require(record["job"]==compact and record["phase"]=="quiescing" and digest(record["plan"])==params["approval"]
            and record["plan"]["site"]==identity and "artifact" not in record and not os.path.lexists(folder/"candidate.enc"),
            "review fixture journal differs")
    try:inspected(identity,history,STORE/"archives")
    except TransactionError as exc:require(str(exc)=="backup anterior exige revisão","unexpected inventory refusal")
    else:raise RuntimeError("review journal did not block restore inventory")
    before=exact_folder(folder,0o700);isolated=BASE/("reviewed-fixture-"+compact)
    require(not os.path.lexists(isolated),"isolated fixture journal already exists")
    folder.rename(isolated)
    require(exact_folder(isolated,0o700)==before and read_record(isolated/"transaction.json")==record,
            "synthetic evidence not preserved")
    inventory,selected=inspected(identity,history,STORE/"archives")
    require(len(selected)==1 and set((STORE/"archives").iterdir())==archive_before,
            "independent restore fixture archive changed")
    print("OK real inventory refused interrupted journal; exact synthetic evidence retained outside disposable history.",flush=True)
    # Construct exactly the pre-capture review shape, from the *synthetic*
    # already recovered fixture. Preserve original interrupted bytes in the
    # isolated folder; the new fixture represents a refused pause before
    # capture. This never touches a real VPS or site.
    from site_backup_active_maintenance import record_for
    from site_hosting_transaction import journal,create
    expected=record["plan"];folder.mkdir(mode=0o700);paused=folder/"http";paused.mkdir(mode=0o700)
    source,http,_=fixture_source(slug)
    from site_backup_active_locks import prove
    with certbot_locks():
        native=native_locks()
        current,_=source(slug,params["fingerprint"],native_locks_proven=lambda:prove(native))
    require(digest(current)==expected["source"],"synthetic original source changed")
    for path,data in http["files"].items():create(paused/("nginx.conf" if path==http["nginx"] else "fpm.conf"),data,0o600)
    create(paused/"maintenance.conf",http["maintenance"],0o600)
    for name,status in (("deactivation.json","review"),("recovery.json","review"),("recovery-parent.json","done")):
        journal(paused/name,record_for(http,http["maintenance"],status),initial=True)
    review={**record,"phase":"review"};journal(folder/"transaction.json",review,initial=True)
    def run_review(op,approval=None):
        args=launcher.review_arguments(op,job,"activefixture.example.net",approval)
        args=[a.replace(str(launcher.HISTORY),str(history)) if a.startswith("--property=ReadWritePaths=") else
              str(APP/"tests/site_backup_review_systemd_smoke.py") if a==launcher.REVIEW_ENTRY else a for a in args]
        args.insert(1,"--setenv=VPS_CONTROL_CI_DISPOSABLE=1")
        result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=70)
        require(result.returncode==0,"review unit refused: "+result.stderr[-1000:]+result.stdout[-500:])
        return json.loads(result.stdout)
    try:launcher.review_scope(job,False)
    except TransactionError:pass
    else:raise RuntimeError("hosting parent accepted as receipt-review unit")
    dry=run_review("plan")
    require(read_record(folder/"transaction.json")==review and not (folder/"reconciliation.json").exists(),
            "dry review changed history")
    applied=run_review("apply",dry["approval"])
    require(applied["status"]=="rolled_back" and read_record(folder/"transaction.json")["phase"]=="rolled_back"
            and read_record(folder/"reconciliation.json")["original"]==review
            and set((STORE/"archives").iterdir())==archive_before and read_record(isolated/"transaction.json")==record,
            "review receipt or archive preservation not proved")
    resumed()
    print("OK dedicated root receipt-review unit: real native locks, plan read-only, exact apply preserves original review, ciphertext and PHP.",flush=True)

if __name__=="__main__":main()
