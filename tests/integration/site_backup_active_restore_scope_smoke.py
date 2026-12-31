"""Disposable real active-site scope swap, native locks and maintenance.

Uses synthetic candidate material ONLY. This proves actual exchange,
maintenance, inverse after a failed publication, and preservation of the
previous files; it does not exercise the archive intake or dispatch path.
"""
import errno,grp,json,os,pwd,sqlite3,sys,time,uuid
from pathlib import Path
from unittest.mock import patch
APP=Path("/opt/vps-control-panel");sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"tests"))
from site_backup_systemd_active_runtime_smoke import fixture_source
import site_backup_active_restore_unit as unit
from site_backup_active_restore_scope import Swap,Active
from site_backup_active_restore_transaction import restore,plan
from site_backup_active_runtime import published_runtime_health,maintenance_health
from site_backup_active_locks import prove
from site_backup_restore_promote import matched_scopes,DIR
from site_backup_maintenance import exact_folder
from site_backup_child import spawn,terminate,PYTHON
from site_backup_pipeline import poll_child
from site_backup_cgroup import ACTIVE_RESTORE_UNIT,check_children,stage_identity,plan_policy
from site_backup_transaction import digest
from site_hosting_transaction import require,create
from site_hosting_tls_transaction import read_record
from site_backup_quiescence import require_only_uid_process
from activate_hosting_site import reload_services
from site_backup_active_maintenance import syntax
from site_removal import wait_idle
BASE=Path("/var/lib/cdns-active-fixture")
SLUG="activefixture"

def fixture_boundary():
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd" and
            {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"somente fixture descartável")

def main():
    fixture_boundary();require(len(sys.argv)==1,"argumentos de fixture recusados")
    require(Path("/proc/self/cgroup").read_text().strip()=="0::"+ACTIVE_RESTORE_UNIT,"cgroup de fixture divergente")
    native=read_record(BASE/"restore-scope-native.json")
    require(prove(native),"locks nativos ausentes")
    source,http,ident=fixture_source(SLUG);root=Path("/srv/vps-control/sites")/SLUG
    account=pwd.getpwnam("vps-site-"+SLUG);ids=(account.pw_uid,account.pw_gid);www=grp.getgrnam("www-data").gr_gid
    paths=tuple(str(BASE) if p=="/var/lib/vps-control-hosting/site-backups" else p for p in unit.PATHS)
    with patch.object(unit,"PATHS",paths):policy,mount=unit.prove_active_restore_unit(SLUG)
    other=root.parent/"restore-other"/"sentinel"
    try:fd=os.open(other,os.O_WRONLY|os.O_NOFOLLOW)
    except OSError as e:require(e.errno==errno.EROFS,"outro site não protegido")
    else:os.close(fd);raise RuntimeError("outro site inesperadamente gravável")
    def guard(children=None):
        require(prove(native) and plan_policy(check_children(children or {},unit=ACTIVE_RESTORE_UNIT),ACTIVE_RESTORE_UNIT)==policy
                and stage_identity(empty=False)==mount,"isolamento de restauração ativa mudou")
        return True
    def active():
        try:
            source(SLUG,"b"*64,native_locks_proven=lambda:prove(native))
            return published_runtime_health(SLUG,http)
        except (OSError,ValueError,RuntimeError):return False
    def paused():
        require_only_uid_process(ids[0]);return maintenance_health(http)
    def wait():
        wait_idle(ids[0],timeout=20);require_only_uid_process(ids[0]);return True
    for force_reverse in (True,False):
        job=uuid.uuid4().hex;folder=BASE/("scope-"+job);folder.mkdir(mode=0o700)
        wrapper=root/(".scope-restore-"+job);wrapper.mkdir(mode=0o700);candidate=wrapper/"candidate";candidate.mkdir(mode=0o700)
        # Synthetic material only, exact selected scope modes. Actual
        # production archive intake remains a separate operation.
        for name,gid,mode in (("public",www,0o750),("data",ids[1],0o700)):
            path=candidate/name;path.mkdir(mode=mode)
            if name=="public":create(path/"index.php",b"<?php echo 'restored fixture';",0o640);os.chown(path/"index.php",ids[0],gid)
            else:
                db=path/"demo.sqlite3"
                with sqlite3.connect(db) as conn:conn.execute("CREATE TABLE fixture(x INTEGER)");conn.execute("INSERT INTO fixture VALUES(99)")
                db.chmod(0o600);os.chown(db,ids[0],gid)
            path.chmod(mode);os.chown(path,ids[0],gid)
        live=os.open(root,DIR);cand=os.open(candidate,DIR)
        try:
            scopes=matched_scopes(live,cand,ident)
            value={"restore":{"site":ident,"archive_id":"a"*64,"manifest_sha256":"b"*64,
                    "fingerprint":"c"*64,"release":digest(policy),"protected":"d"*64,"scopes":scopes},
                   "publication":digest(source(SLUG,"b"*64,native_locks_proven=lambda:prove(native))[0])}
            def verify(_):
                code="""import sys,sqlite3;from pathlib import Path
p=Path(sys.argv[1])
assert (p/'public/index.php').read_text()=="<?php echo 'restored fixture';"
with sqlite3.connect('file:'+str(p/'data/demo.sqlite3')+'?mode=ro',uri=True) as db:
 assert db.execute('SELECT x FROM fixture').fetchone()==(99,)
"""
                proc=spawn(ids,(),[PYTHON,"-I","-B","-c",code,str(root)],limit=1024*1024)
                try:poll_child(proc,ids[0],deadline=time.monotonic()+15,guard=guard)
                finally:terminate(proc)
                return True
            # Scope adapter asks the active adapter for exact protected pause.
            active_rt=None
            swap=Swap(value["restore"],live,cand,folder,wrapper,candidate,exact_folder(wrapper,0o700),exact_folder(candidate,0o700),
                      lambda:active_rt.paused(plan(value)),guard,verify)
            active_rt=Active(value,job,folder,swap,http,boundary=lambda:prove(native),syntax=syntax,
                             reload_services=reload_services,wait_idle=wait,prove_active=active,prove_paused=paused)
            if force_reverse:
                # Simulate refusal before resume; actual exact maintenance
                # still holds and the actual scopes must be reversed.
                with patch.object(active_rt,"resume_restored",return_value=False):
                    try:restore(active_rt,job,digest(plan(value)),confirmed=True,downtime=True,snapshot=True)
                    except RuntimeError:require(read_record(folder/"active.json")["phase"]=="rolled_back" and active_rt.active_original(plan(value)),"reversão ativa não comprovada")
                    else:raise RuntimeError("falha não injetada")
            else:
                require(restore(active_rt,job,digest(plan(value)),confirmed=True,downtime=True,snapshot=True)["originals_preserved"],"restauração ativa não comprovada")
                require(read_record(folder/"active.json")["phase"]=="done" and swap.observe()=={n:{"original":r["candidate"],"candidate":r["original"]} for n,r in scopes.items()},"originais não retidos")
        finally:os.close(live);os.close(cand)
    require(other.read_bytes()==b"not selected" and guard(),"outra árvore alterada")
    print("OK disposable active PHP scope swap, real 503/drain/resume, inverse after committed swap and original directories preserved.",flush=True)
if __name__=="__main__":main()
