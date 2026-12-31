"""Disposable actual active backup runtime: real Nginx/PHP and Certbot locks,
actual no-swap child, authenticated archive, maintenance response, resume.
The panel inventory/release/optional-component registry are synthetic only.
"""
import json,os,pwd,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
import site_backup_active_runtime as rt
import site_backup_active_unit as unit
import site_backup_maintenance as base
from site_backup_active_locks import prove
from site_backup_active_request import consume,contract
from site_backup_active_maintenance import render,prove_current
from site_backup_keyring import Keyring
from site_backup_transaction import digest
from site_hosting_transaction import require,check_file,check_link
from site_backup_quiescence import require_only_uid_process
from hosting_request_receipt import read_exact
from site_specs import SiteSpec
from site_backup_cgroup import stage_identity
from activate_hosting_site import run
BASE=Path("/var/lib/cdns-active-fixture");STORE=BASE/"store";HISTORY=STORE/"jobs";ARCHIVES=STORE/"archives"
QUEUE=BASE/"queue";REQUESTS=STORE/"active-requests";IPS={"8.8.8.8"}
def fixture_source(slug):
    spec=SiteSpec(slug,"activefixture.example.net");account=pwd.getpwnam(spec.user)
    identity={"slug":slug,"domain":spec.domain,"site_id":2,"created_at":2,"uid":account.pw_uid,"runtime":"php"}
    root=Path(spec.root).parent
    # Use fixture files from the parent, not any actual panel state.
    nginx=Path("/etc/nginx/sites-available/vps-site-activefixture.conf")
    pool=Path("/etc/php/8.4/fpm/pool.d/vps-site-activefixture.conf")
    link=Path("/etc/nginx/sites-enabled/vps-site-activefixture.conf")
    from site_hosting_plan import _public_server
    original={nginx:_public_server(spec,sorted(IPS)).encode("ascii"),pool:spec.fpm_pool(workers=1).encode("ascii")}
    body=render(slug,[spec.domain],IPS,False)
    http={"slug":slug,"files":original,"link":link,"nginx":nginx,"tls":None,"maintenance":body,"addresses":sorted(IPS),"domains":[spec.domain]}
    def source(slug_arg,fp,*,native_locks_proven,disabled_backup=None,worker=None,recovery_backup=None):
        require(slug_arg==slug and fp=="b"*64 and native_locks_proven(),"fixture source/locks differ")
        if disabled_backup is not None:
            require(prove_current(http,body,Path(disabled_backup),paused=True),"paused fixture not proved")
            require_only_uid_process(account.pw_uid,worker)
        elif recovery_backup is not None:prove_current(http,body,Path(recovery_backup),paused=False)
        else:
            for path,data in original.items():check_file(path,data)
            check_link(link,nginx)
        info=root.lstat()
        return {"site":identity,"fingerprint":fp,"source_device":info.st_dev,"source_inode":info.st_ino,
                "runtime":{"fixture":digest({str(p):__import__("hashlib").sha256(data).hexdigest() for p,data in original.items()})}},http
    return source,http,identity

def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable only")
    require(len(sys.argv)==3 and sys.argv[1]=="activefixture","fixture args invalid")
    slug,job=sys.argv[1:];source,http,identity=fixture_source(slug)
    paths=tuple(str(BASE) if p=="/var/lib/vps-control-hosting/site-backups" else p for p in unit.PATHS)
    def services():
        for svc in ("nginx.service","php8.4-fpm.service"):run("/usr/bin/systemctl","is-active","--quiet",svc)
        listening=run("/usr/bin/ss","-H","-ltn",capture_output=True,text=True).stdout
        return {"fixture":sorted(set(line.split()[3] for line in listening.splitlines()))}
    pair={"fixture":"approved disposable pair"};ring=Keyring(BASE/"keys",0)
    def reader(job):return read_exact(QUEUE/(job+".hosting-request"),pwd.getpwnam("vps-control-agent").pw_uid,lambda p:bool(contract(p)))
    def proof_unit():unit.prove_active_unit();return True
    # Prove the production failure under the original worker cap set.
    # Do not change that set or the system-wide low-port threshold.
    import subprocess
    direct=subprocess.run(["/usr/sbin/nginx","-t"],capture_output=True,text=True,timeout=15)
    require(direct.returncode!=0 and "bind()" in direct.stderr and "Permission denied" in direct.stderr,
            "restricted worker must not bind privileged ports")
    rt.syntax()
    print("OK restricted worker cannot bind privileged ports; fixed private-network syntax child passed.",flush=True)
    with patch.object(unit,"PATHS",paths),patch.multiple(base,STORE=STORE,HISTORY=HISTORY,ARCHIVES=ARCHIVES),patch.multiple(rt,
          ARCHIVES=ARCHIVES,source_material=source,compatible_pair=lambda _:pair,locked=lambda j,fn,**kw:fn(pair),
          system_keyring=lambda _:ring,service_proof=services,hosting_capacity_inventory=lambda _:(0,[],SimpleNamespace(total=0)),
          read_ips=lambda:IPS,pressure=lambda:0.0,available_memory=lambda:1024*1024,maintenance_window=lambda:True):
        if os.getenv("CDNS_FIXTURE_INTERRUPT")=="after-pause":
            original_quiesce=rt.ActiveRuntime.quiesce
            def interrupted(self,expected):
                require(original_quiesce(self,expected),"fixture did not pause")
                print("OK fixture reached exact maintenance before forced process exit.",flush=True)
                os._exit(97)
            with patch.object(rt.ActiveRuntime,"quiesce",interrupted):
                consume(slug,job,reader,rt.run,unit_proof=proof_unit,root=REQUESTS)
            raise RuntimeError("fixture did not terminate")
        result=consume(slug,job,reader,rt.run,unit_proof=proof_unit,root=REQUESTS)
        if "archive_id" in result:
            require(stage_identity() and rt.published_runtime_health(slug,http),"active runtime not resumed")
            require((ARCHIVES/(result["archive_id"]+".enc")).is_file() and result["files"]==2,"active archive not proved")
            print("OK active PHP backup: native Certbot locks, exact maintenance 503 and preserved listeners, UID-only capture after drain, cleanup and resumed site before encrypted archive publication.",flush=True)
        else:print("OK active PHP plan with native locks and exact canonical runtime.",flush=True)
if __name__=="__main__":main()
