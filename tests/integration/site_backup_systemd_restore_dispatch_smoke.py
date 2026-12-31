"""Disposable launcher executes from the real backup-service sandbox.
Only fixture paths and entrypoint are substituted; systemd-run, root handoff,
actual queue read/receipt, service cgroup and journal are real.
"""
import json,os,pwd,sys,uuid
from pathlib import Path
from unittest.mock import patch
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
import site_backup_restore_launcher as launcher
from site_backup_restore_request import prepare,contract
from site_backup_restore_unit import arguments
from site_backup_inventory import inspected
from site_backup_cgroup import prove,stage_identity
from site_hosting_transaction import require
from hosting_request_receipt import read_exact
from hosting_dispatch import exclusive
BASE=Path("/var/lib/cdns-backup-fixture");STORE=BASE/"store";QUEUE=BASE/"queue";REQUESTS=STORE/"restore-requests"

def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable systemd required")
    prove();stage_identity()
    slug="backupfixture";site=pwd.getpwnam("vps-site-"+slug);agent=pwd.getpwnam("vps-control-agent")
    identity={"slug":slug,"domain":"backupfixture.test","site_id":1,"created_at":1,"uid":site.pw_uid,"runtime":"php"}
    _,selected=inspected(identity,STORE/"jobs",STORE/"archives")
    require(len(selected)==1,"fixture archive inventory differs");archive=next(iter(selected))
    def fixture_arguments(slug,job):
        args=arguments(slug,job)
        args=[arg.replace("/var/lib/vps-control-hosting/site-backups",str(BASE)) if arg.startswith("--property=ReadWritePaths=") else arg for arg in args]
        args[-3]=str(APP/"tests/site_backup_systemd_restore_runtime_smoke.py")
        args.insert(1,"--setenv=VPS_CONTROL_CI_DISPOSABLE=1")
        return args
    def fixture_prepare(params,job,q):return prepare(params,job,q,root=REQUESTS)
    def dispatch(params):
        job=str(uuid.uuid4());path=QUEUE/(job+".hosting-request")
        with path.open("x") as f:json.dump(params,f)
        path.chmod(0o600);os.chown(path,agent.pw_uid,agent.pw_gid)
        parsed,q=read_exact(path,agent.pw_uid,lambda p:bool(contract(p)))
        with exclusive(BASE/"dispatch.lock") as acquired:
            require(acquired,"dispatch lock unavailable")
            with patch.multiple(launcher,prepare=fixture_prepare,arguments=fixture_arguments):
                result=launcher.launch(parsed,job,q)
        path.unlink() # disposable exact synthetic request
        return job,result
    params={"action":"backup-site-restore-plan","slug":slug,"fingerprint":"b"*64,"archive_id":archive}
    plan_job,plan=dispatch(params)
    job,result=dispatch({**params,"action":"backup-site-restore-apply","approval":plan["approval"],"snapshot":True})
    require(result=={"status":"done","site":slug,"archive_id":archive,"originals_preserved":True},"runtime restore result invalid")
    require(json.loads((REQUESTS/(job+".json")).read_text())["phase"]=="done","root request not recorded")
    from site_backup_restore_retained import retained
    from site_backup_stream_worker import ROOT
    from site_backup_child import spawn,terminate,PYTHON
    from site_backup_pipeline import poll_child
    from site_backup_cgroup import check_children,plan_policy
    root=Path("/srv/vps-control/sites")/slug
    require(len(retained(root,identity,history=STORE/"restorations"))==1,"retained root receipt absent")
    stage=ROOT/"post-restore-capture";stage.mkdir(mode=0o700);os.chown(stage,site.pw_uid,site.pw_gid)
    policy=plan_policy(prove())
    code="""import sys,json;sys.path.insert(0,'/opt/vps-control-panel/installer/debian')
from site_backup_capture import capture
from pathlib import Path
a,b=map(Path,sys.argv[1:3]);identity=json.loads(sys.argv[3])
out=capture(a,b,identity,guard=lambda:True,max_bytes=1048576)
assert out['files']==2 and out['sqlite_copies']=={'data/fixture.sqlite3'}
assert not any(p.name.startswith('.restore-') for p in b.iterdir())
"""
    child=spawn((site.pw_uid,site.pw_gid),(),[PYTHON,"-I","-B","-c",code,str(root),str(stage),json.dumps(identity)],limit=1048576)
    try:poll_child(child,site.pw_uid,deadline=__import__("time").monotonic()+15,
                   guard=lambda children:plan_policy(check_children(children))==policy)
    finally:terminate(child)
    require(len(retained(root,identity,history=STORE/"restorations"))==1,"retained proof changed during capture")
    print("OK backup-service sandbox launches exact scoped systemd restore, root handoff and actual plan/apply; subsequent site UID capture excludes exact protected originals.",flush=True)
if __name__=="__main__":main()
