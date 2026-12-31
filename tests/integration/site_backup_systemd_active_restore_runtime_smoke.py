"""Real active archive restoration in the disposable dedicated child.

Only inventory/release and fixture store are substituted, as in the existing
active backup and reserved restore integration fixtures.
"""
import os,pwd,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"));sys.path.insert(0,str(APP/"tests"))
import site_backup_active_restore_runtime as active
import site_backup_restore_runtime as rt
import site_backup_active_restore_unit as unit
import site_backup_maintenance as base
from site_backup_active_request import consume
from site_backup_restore_retained import retained
from site_backup_keyring import Keyring
from site_backup_systemd_active_runtime_smoke import fixture_source
from hosting_request_receipt import read_exact
from site_hosting_transaction import require
from site_backup_cgroup import stage_identity
from activate_hosting_site import run
BASE=Path("/var/lib/cdns-active-fixture");STORE=BASE/"store";HISTORY=STORE/"jobs";ARCHIVES=STORE/"archives"
QUEUE=BASE/"queue";REQUESTS=STORE/"active-requests";RESTORATIONS=STORE/"restorations"
def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd" and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"}
            and len(sys.argv)==3 and sys.argv[1]=="activefixture","somente fixture")
    slug,job=sys.argv[1:];source,http,ident=fixture_source(slug)
    def scoped_source(*args,**kwargs):
        kwargs.pop("pending_restore",None);kwargs.pop("recovering_restore",None)
        require(kwargs.pop("scoped_restore",False) is True,"active restore must request exact scoped mount proof")
        # Use the real production mount guard against the actual selected
        # site mount, not a synthetic publication-only boundary.
        from site_backup_active_boundary import publication_mounts
        from site_backup_restore_unit import site_path
        require(publication_mounts(slug,site_path(slug),Path("/proc/self/mountinfo").read_text(),scoped_restore=True),
                "active restore selected mount not proved")
        return source(*args,**kwargs)
    paths=tuple(str(BASE) if p=="/var/lib/vps-control-hosting/site-backups" else p for p in unit.PATHS)
    def services():
        for svc in ("nginx.service","php8.4-fpm.service"):run("/usr/bin/systemctl","is-active","--quiet",svc)
        listening=run("/usr/bin/ss","-H","-ltn",capture_output=True,text=True).stdout
        return {"fixture":sorted(set(line.split()[3] for line in listening.splitlines()))}
    pair={"fixture":"approved disposable pair"};ring=Keyring(BASE/"keys",0)
    def reader(job):return read_exact(QUEUE/(job+".hosting-request"),pwd.getpwnam("vps-control-agent").pw_uid,lambda p:bool(active.contract(p)))
    def proof_unit():unit.prove_active_restore_unit(slug);return True
    with patch.object(unit,"PATHS",paths),patch.multiple(base,STORE=STORE,HISTORY=HISTORY,ARCHIVES=ARCHIVES),patch.multiple(rt,
         STORE=STORE,HISTORY=HISTORY,ARCHIVES=ARCHIVES,RESTORATIONS=RESTORATIONS,
         retained=lambda root,ident,**kw:retained(root,ident,history=RESTORATIONS,**kw),
         system_keyring=lambda _:ring,service_proof=services,hosting_capacity_inventory=lambda _:(0,[],SimpleNamespace(total=0)),
         read_ips=lambda:{"8.8.8.8"},pressure=lambda:0.0,available_memory=lambda:1024*1024),patch.multiple(active,
         source_material=scoped_source,compatible_pair=lambda _:pair,locked=lambda j,fn,**kw:fn(pair),
         service_proof=services,maintenance_window=lambda:True):
        if os.getenv("CDNS_RESTORE_INTERRUPT")=="after-pause":
            original_pause=active.Context.pause
            def interrupted(self,state):
                require(original_pause(self,state),"pausa sintética não comprovada")
                print("OK active restore fixture forced exit after verified maintenance before archive materialization.",flush=True)
                os._exit(97)
            with patch.object(active.Context,"pause",interrupted):
                consume(slug,job,reader,active.run,unit_proof=proof_unit,root=REQUESTS)
            raise RuntimeError("fixture não interrompida")
        result=consume(slug,job,reader,active.run,unit_proof=proof_unit,root=REQUESTS)
        if result.get("status")=="done":
            require(stage_identity() and active.published_runtime_health(slug,http),"runtime de restauração não retomado")
            print("OK real authenticated active archive restoration, scoped UID verification, original retention, stage cleanup and PHP resumed.",flush=True)
        elif "approval" in result:print("OK exact active restore plan with archive and publication.",flush=True)
        else:raise RuntimeError("restore sintético não comprovado")
if __name__=="__main__":main()
