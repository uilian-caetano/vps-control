"""Actual native Certbot lock parent in disposable hosting-worker unit.
Only fixture queue/store and child entrypoint substituted. No public network.
"""
import json,os,pwd,sys,uuid,urllib.request
from pathlib import Path
from unittest.mock import patch
APP=Path("/opt/vps-control-panel");sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
import site_backup_active_launcher as launcher
from site_backup_active_request import prepare,contract
from site_backup_active_unit import arguments
from site_hosting_transaction import require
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
    with urllib.request.urlopen(req,timeout=8) as r:require(r.read(128)==b"active fixture","PHP was not resumed")
    print("OK active fixture resumed PHP request through actual parent/native lock handoff.",flush=True)
if __name__=="__main__":main()
