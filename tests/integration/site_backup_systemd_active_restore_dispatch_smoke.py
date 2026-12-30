"""Actual native lock parent and root handoff to scoped active restore."""
import json,os,pwd,sys,uuid,time,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
APP=Path("/opt/vps-control-panel");sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
import site_backup_active_launcher as launcher
from site_backup_active_request import prepare,pending,receipts
import site_backup_active_request as active_request
import site_backup_active_restore_recovery as recovery
from site_backup_active_locks import collect as collect_locks
from site_removal_renewal import certbot_locks
from site_hosting_tls_transaction import read_record
import subprocess
sys.path.insert(0,str(APP/"tests"))
from site_backup_systemd_active_runtime_smoke import fixture_source
from site_backup_active_restore_runtime import contract
from site_backup_active_restore_unit import arguments
from site_hosting_transaction import require
from hosting_request_receipt import read_exact
from hosting_dispatch import exclusive
BASE=Path("/var/lib/cdns-active-fixture");STORE=BASE/"store";QUEUE=BASE/"queue";REQUESTS=STORE/"active-requests"
def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"somente fixture")
    slug="activefixture";agent=pwd.getpwnam("vps-control-agent")
    archives=list((STORE/"archives").glob("*.enc"));require(len(archives)==1,"arquivo sintético não encontrado")
    archive_id=archives[0].stem
    def args(params,job):
        data=arguments(params["slug"],job)
        data=[x.replace("/var/lib/vps-control-hosting/site-backups",str(BASE)) if x.startswith("--property=ReadWritePaths=") else x for x in data]
        data[-3]=str(APP/"tests/site_backup_systemd_active_restore_runtime_smoke.py")
        data.insert(1,"--setenv=VPS_CONTROL_CI_DISPOSABLE=1");return data
    def prep(params,job,q,native):return prepare(params,job,q,native,root=REQUESTS)
    def dispatch(params):
        job=str(uuid.uuid4());path=QUEUE/(job+".hosting-request")
        with path.open("x") as f:json.dump(params,f)
        path.chmod(0o600);os.chown(path,agent.pw_uid,agent.pw_gid)
        parsed,q=read_exact(path,agent.pw_uid,lambda p:bool(contract(p)))
        with exclusive(BASE/"dispatch.lock") as acquired:
            require(acquired,"dispatch lock unavailable")
            with patch.multiple(launcher,prepare=prep,selected_arguments=args,selected_recover=lambda *_:False):
                result=launcher.launch(parsed,job,q)
        path.unlink();return result
    plan=dispatch({"action":"backup-active-restore-plan","slug":slug,"fingerprint":"b"*64,"archive_id":archive_id})
    result=dispatch({"action":"backup-active-restore-apply","slug":slug,"fingerprint":"b"*64,"archive_id":archive_id,
                     "approval":plan["approval"],"snapshot":True,"downtime":True})
    require(result=={"status":"done","site":slug,"archive_id":archive_id,"originals_preserved":True},"recibo sintético divergente")
    req=urllib.request.Request("http://127.0.0.1/",headers={"Host":"activefixture.example.net"})
    deadline=time.monotonic()+15
    while True:
        try:
            with urllib.request.urlopen(req,timeout=3) as r:require(r.status==200 and r.read(128)==b"active fixture","resposta restaurada divergente")
            break
        except urllib.error.HTTPError as e:
            require(e.code==503 and e.headers.get("X-CDNS-Maintenance")==slug and time.monotonic()<deadline,"PHP não retomado")
            time.sleep(.25)
    print("OK real encrypted active restore root handoff and original PHP publication resumed.",flush=True)
    # New independently authorized plan, then interrupt after the exact
    # maintenance response and before creating any candidate scope.
    plan=dispatch({"action":"backup-active-restore-plan","slug":slug,"fingerprint":"b"*64,"archive_id":archive_id})
    params={"action":"backup-active-restore-apply","slug":slug,"fingerprint":"b"*64,"archive_id":archive_id,
            "approval":plan["approval"],"snapshot":True,"downtime":True}
    job=str(uuid.uuid4());path=QUEUE/(job+".hosting-request")
    with path.open("x") as f:json.dump(params,f)
    path.chmod(0o600);os.chown(path,agent.pw_uid,agent.pw_gid)
    _,q=read_exact(path,agent.pw_uid,lambda p:bool(contract(p)))
    with exclusive(BASE/"dispatch.lock") as acquired:
        require(acquired,"dispatch lock unavailable")
        with certbot_locks():
            prepare(params,job,q,collect_locks(),root=REQUESTS)
            command=args(params,job);command.insert(1,"--setenv=CDNS_RESTORE_INTERRUPT=after-pause")
            result=subprocess.run(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=265)
            require(result.returncode!=0 and launcher.selected_stopped(params),"interrupção não comprovada")
    require(pending(root=REQUESTS),"recibo de restauração interrompida ausente")
    # The child already proved the exact 503 before exiting. A stale
    # graceful Nginx worker can still briefly return 502 while FPM is down.
    # Require eventual exact managed 503; never accept 502 as proof.
    deadline=time.monotonic()+8
    while True:
        try:
            with urllib.request.urlopen(req,timeout=3):raise RuntimeError("site not paused")
        except urllib.error.HTTPError as e:
            if e.code==503:
                require(e.headers.get("X-CDNS-Maintenance")==slug and e.headers.get("Retry-After")=="60","manutenção exata não comprovada")
                break
            require(e.code==502 and time.monotonic()<deadline,"manutenção exata não comprovada")
            time.sleep(.25)
    source,_,_=fixture_source(slug)
    def scoped_source(*a,**kw):
        kw.pop("pending_restore",None);kw.pop("recovering_restore",None);return source(*a,**kw)
    pair={"fixture":"approved disposable pair"}
    with exclusive(BASE/"dispatch.lock") as acquired:
        require(acquired,"recovery lock unavailable")
        with patch.object(active_request,"REQUESTS",REQUESTS),patch.multiple(recovery,RESTORATIONS=STORE/"restorations",
                  source_material=scoped_source,compatible_pair=lambda _:pair),patch.object(launcher,"recovery_locked",lambda j,fn:fn(pair)):
            outcome=launcher.recover_interrupted(job,q)
            require(outcome=={"status":"review"} and not pending(root=REQUESTS),"recuperação da publicação não comprovada")
            require(launcher.recover_interrupted(job,q)=={"status":"review"},"recuperação repetida")
    require(read_record(REQUESTS/(job+".json"))["phase"]=="recovered","recibo de recuperação divergente")
    path.unlink()
    deadline=time.monotonic()+15
    while True:
        try:
            with urllib.request.urlopen(req,timeout=3) as r:require(r.status==200 and r.read(128)==b"active fixture","origem restaurada divergente")
            break
        except urllib.error.HTTPError as e:
            require(e.code==503 and e.headers.get("X-CDNS-Maintenance")==slug and time.monotonic()<deadline,"recuperação não retomou PHP")
            time.sleep(.25)
    print("OK active restore forced child interruption before materialization, parent recovered exact original publication without replay.",flush=True)
if __name__=="__main__":main()
