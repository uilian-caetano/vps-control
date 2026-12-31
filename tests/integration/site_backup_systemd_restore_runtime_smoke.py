"""Disposable real systemd queue handoff and reserved restore runtime.
Service inventory/maintenance locks/release/key-store location are synthetic;
request inode, root journal, transient confinement, archive authentication,
materialization, exact post-swap manifest and retained originals are real.
"""
import errno,grp,json,os,pwd,sys
from pathlib import Path
from unittest.mock import patch
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
import site_backup_restore_runtime as rt
from site_backup_restore_retained import retained
from site_backup_restore_unit import prove_restore
from site_backup_restore_request import consume,contract
from site_backup_inventory import inspected
from site_backup_keyring import Keyring
from site_backup_quiescence import require_only_uid_process
from site_backup_cgroup import stage_identity
from site_hosting_transaction import require
from hosting_request_receipt import read_exact
from types import SimpleNamespace
BASE=Path("/var/lib/cdns-backup-fixture");STORE=BASE/"store";HISTORY=STORE/"jobs";ARCHIVES=STORE/"archives"
RESTORATIONS=STORE/"restorations";REQUESTS=STORE/"restore-requests";QUEUE=BASE/"queue"

def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable systemd required")
    require(len(sys.argv)==3 and sys.argv[1]=="backupfixture","fixture args invalid")
    slug,job=sys.argv[1:];account=pwd.getpwnam("vps-site-"+slug)
    identity={"slug":slug,"domain":"backupfixture.test","site_id":1,"created_at":1,"uid":account.pw_uid,"runtime":"php"}
    root=Path("/srv/vps-control/sites")/slug;other=root.parent/"restore-other"/"sentinel"
    try:fd=os.open(other,os.O_WRONLY|os.O_NOFOLLOW)
    except OSError as exc:require(exc.errno==errno.EROFS,"other site not proven read-only")
    else:os.close(fd);raise RuntimeError("other site unexpectedly writable")
    policy,mount=prove_restore(slug);ring=Keyring(BASE/"keys",0);pair={"fixture":"approved disposable pair"}
    def reserved(slug_arg,fingerprint,*,worker=None,scoped_restore=False):
        require(slug_arg==slug and fingerprint=="b"*64 and scoped_restore is True,"fixture boundary mismatch")
        require_only_uid_process(account.pw_uid,worker)
        info=root.lstat()
        return {"site":identity,"fingerprint":fingerprint,"source_device":info.st_dev,"source_inode":info.st_ino}
    def proof():
        require(prove_restore(slug)==(policy,mount),"restore proof changed");return True
    def reader(job):
        return read_exact(QUEUE/(job+".hosting-request"),pwd.getpwnam("vps-control-agent").pw_uid,lambda p:bool(contract(p)))
    def retained_fixture(root,identity,*,pending=None):
        return retained(root,identity,history=RESTORATIONS,pending=pending)
    with patch.multiple(rt,STORE=STORE,HISTORY=HISTORY,ARCHIVES=ARCHIVES,RESTORATIONS=RESTORATIONS,
             reserved_boundary=reserved,private_storage=lambda:"fixture-root-store",
             system_keyring=lambda _:ring,compatible_pair=lambda _:pair,locked=lambda j,fn,**kw:fn(pair),
             service_proof=lambda:{"fixture":"no running site service"},hosting_capacity_inventory=lambda _:(0,[],SimpleNamespace(total=0)),
             read_ips=lambda:[],pressure=lambda:0.0,available_memory=lambda:1024*1024,retained=retained_fixture):
        result=consume(slug,job,reader,rt.run,proof=proof,root=REQUESTS)
    if result.get("status")=="done":
        require(result["originals_preserved"] and len(retained_fixture(root,identity))==1,"retained record not proved")
        require(stage_identity()==mount and other.read_bytes()==b"not selected","restore scope or staging changed")
        print("OK real runtime receipt, authenticated restore, full post-swap UID verification, retained originals and cleaned staging.",flush=True)
    else:
        require(set(result)=={"site","archive_id","approval"},"plan receipt invalid")
        print("OK real runtime plan under scoped transient unit and exact queue inode.",flush=True)
if __name__=="__main__":main()
