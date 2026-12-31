"""Actual authenticated archive -> scoped filesystem restore in disposable CI.
Uses the same synthetic backup made by the preceding fixture. No real
site, operational approvals, live services, user data or production dispatch.
"""
import errno,grp,json,os,pwd,stat,subprocess,sys,time,uuid
from pathlib import Path
sys.path.insert(0,"/opt/vps-control-panel/installer/debian")
from site_backup_restore_unit import prove_restore
from site_backup_cgroup import RESTORE_UNIT,check_children,stage_identity,plan_policy,admit
from site_backup_child import spawn,terminate,PYTHON,trusted_entry,APP
from site_backup_pipeline import poll_child,receipt,wait_ready,limits
from site_backup_quiescence import process_start,require_only_uid_process
from site_backup_inventory import inspected
from site_backup_keyring import Keyring
from site_backup_restore_pipeline import staged_restore
from site_backup_restore_scope import exchange
from site_backup_restore_materialization import materialize_authenticated
from site_backup_restore_promote import promote,matched_scopes,DIR
from site_backup_restore_transaction import apply,plan
from site_backup_transaction import digest
from site_backup_maintenance import exact_folder
from site_hosting_transaction import require,journal
from site_backup_stream_worker import ROOT

def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable systemd required")
    slug="backupfixture";site=pwd.getpwnam("vps-site-"+slug);ids=(site.pw_uid,site.pw_gid)
    identity={"slug":slug,"domain":"backupfixture.test","site_id":1,"created_at":1,"uid":ids[0],"runtime":"php"}
    policy,tmp=prove_restore(slug)
    root=Path("/srv/vps-control/sites")/slug
    other=root.parent/"restore-other"/"sentinel"
    try:fd=os.open(other,os.O_WRONLY|os.O_NOFOLLOW)
    except OSError as exc:require(exc.errno==errno.EROFS,"other site is not proven read-only")
    else:os.close(fd);raise RuntimeError("other site unexpectedly writable")
    storage=Path("/var/lib/cdns-backup-fixture");history=storage/"store/jobs";archives=storage/"store/archives"
    listing,selected=inspected(identity,history,archives)
    require(len(selected)==1,"fixture archive inventory differs")
    archive_id,entry=next(iter(selected.items()))
    ring=Keyring(storage/"keys",0);expected=entry["receipt"];size=entry["admitted_bytes"]
    require(ring.inspect(identity)==entry["key_id"],"fixture key mismatch")
    plain,_=limits(size);admit(size,plain,check_children({},unit=RESTORE_UNIT))
    def guard(children):
        require(plan_policy(check_children(children,unit=RESTORE_UNIT),RESTORE_UNIT)==policy
                and stage_identity(empty=False)==tmp,"restore confinement changed")
        return True
    def boundary(worker=None):
        require_only_uid_process(ids[0],worker);return True
    def verify_content(code,path):
        proc=spawn(ids,(),[PYTHON,"-I","-B","-c",code,str(path)],limit=size)
        try:poll_child(proc,ids[0],deadline=time.monotonic()+15,guard=guard)
        finally:terminate(proc)
        return True
    live_code="""import sqlite3,sys;from pathlib import Path
p=Path(sys.argv[1])
assert (p/'public/index.php').read_text()=='synthetic reserved-site backup'
with sqlite3.connect('file:'+str(p/'data/fixture.sqlite3')+'?mode=ro',uri=True) as db:
 assert db.execute('SELECT x FROM fixture').fetchone()==(42,)
"""
    for fail in (True,False):
        job=uuid.uuid4().hex;parent=ROOT/job;parent.mkdir(mode=0o711);parent.chmod(0o711)
        snap=parent/"snapshot";snap.mkdir(mode=0o700);os.chown(snap,*ids)
        fd=os.open(archives/(archive_id+".enc"),os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            require((os.fstat(fd).st_dev,os.fstat(fd).st_ino)==entry["inode"],"archive changed")
            recovered=staged_restore(identity,job,size,site_ids=ids,ring=ring,keyid=entry["key_id"],
                                     boundary=boundary,cipher_fd=fd,expected=expected,guard=guard)
        finally:os.close(fd)
        require(recovered["manifest_sha256"]==expected["manifest_sha256"],"archive proof lost")
        wrapper,candidate,wrapper_initial,candidate_id=materialize_authenticated(
            identity,job,size,recovered,boundary=boundary,guard=guard)
        a=os.open(root,DIR);b=os.open(candidate,DIR)
        try:
            scopes=promote(a,b,identity,ids[1],grp.getgrnam("www-data").gr_gid,guard=lambda:boundary() and guard({}))
            wrapper.chmod(0o700)
            stamp=storage/("restore-"+job+".json")
            value={"site":identity,"archive_id":archive_id,"manifest_sha256":expected["manifest_sha256"],
                   "fingerprint":"b"*64,"release":digest(policy),"protected":"c"*64,"scopes":scopes}
            class Runtime:
                def preflight(self):return value
                def observe(self):return matched_scopes(a,b,identity)
                def inactive(self,_):return boundary() and guard({})
                def protected(self,_):return (exact_folder(wrapper,0o700)==wrapper_id
                    and exact_folder(candidate,0o700)==candidate_id and guard({}))
                def record(self,row,initial):journal(stamp,row,initial=initial)
                def exchange(self,name,expected):return exchange(a,b,name,expected)
                def verify_restored(self,_):return verify_content(live_code,root) and not fail
                def preserve_original(self,_,after):return self.observe()==after
            wrapper_id=exact_folder(wrapper,0o700)
            rt=Runtime()
            if fail:
                try:apply(rt,job,digest(plan(value)),confirmed=True,snapshot=True)
                except RuntimeError:require(json.loads(stamp.read_text())["phase"]=="rolled_back" and rt.observe()==scopes,"rollback not proved")
                else:raise RuntimeError("forced fixture failure not rolled back")
                # Original synthetic content deliberately differs from archive.
                require((root/"public/index.php").read_bytes()==b"synthetic changed before restore","original not preserved")
            else:
                result=apply(rt,job,digest(plan(value)),confirmed=True,snapshot=True)
                require(result["originals_preserved"] and json.loads(stamp.read_text())["phase"]=="done"
                        and (candidate/"public/index.php").read_bytes()==b"synthetic changed before restore","original not retained")
                require(stat.S_IMODE((root/"public").stat().st_mode)==0o750
                        and stat.S_IMODE((root/"public/index.php").stat().st_mode)==0o640
                        and stat.S_IMODE((root/"data/fixture.sqlite3").stat().st_mode)==0o600,"restored modes differ")
        finally:os.close(a);os.close(b)
        # Tmpfs staging deliberately remains in this private disposable unit;
        # its mount is torn down on exit. Production must explicitly retire.
    require(guard({}) and other.read_bytes()==b"not selected","restore escaped selected site")
    print("OK actual isolated per-site restoration, authenticated archive and exact UID materialization, scope modes, journaled rollback, originals retained; other site read-only.",flush=True)
if __name__=="__main__":main()
