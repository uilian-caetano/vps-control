"""Root-only mixed SFTP lifecycle, no queue/UI entry point yet.

Requires exact site fingerprint, a prepared dedicated PAM policy and
ingress for password mode, and the same maintenance/account locks as the
legacy lifecycle. Passwords never change Unix shadow, admin SSH or firewall.
The only persistent credential bytes are the current root-private hash file.
"""
import argparse,fcntl,json,os,stat,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_hosting_transaction import require,directory,journal,sync_directory
from site_publication_journal import JOB
from site_sftp_identity import STATE,live_identity,require_revoked,check_mount,FP
from site_sftp_lifecycle import histories
from site_sftp_mixed_inventory import validate,change,projection
from site_sftp_mixed_store import read_registry,commit_registry
from site_sftp_password_store import read as read_passwords
from site_sftp_mixed_files import verify_actual,apply
from site_sftp_mixed_sshd import verify_candidate,verify_live
from site_sftp_password_pam import PAM,verify_policy,admin_snapshot
from site_sftp_password_ingress import decrypt
from site_sftp_plan import HOSTKEY
from site_sftp_sshd import prepare_hostkey
from site_sftp_mount import root_dir,mountinfo,mount_record
import site_sftp_systemd as system

CONFIG=Path(HOSTKEY).parent
UNITS=system.UNIT_ROOT


def verify_identities(records,lookup):
    records=validate(records)
    for r in records:
        site,uid,gid=lookup(r["slug"])
        require((site.slug,site.domain,site.local,site.user,uid,gid)==
                (r["slug"],r["domain"],r["local"],r["user"],r["uid"],r["gid"]),
                "identidade SFTP mudou")
    return records


def coordinator(state,old,new,old_hashes,new_hashes,job,runtime):
    old,new=validate(old),validate(new);require(JOB.fullmatch(job),"job invalido")
    # Validate exact credentials without persisting them in transaction JSON.
    projection(old,old_hashes);projection(new,new_hashes)
    state=Path(state);history=histories(state);require(read_registry(state)==old,"inventario SFTP alterado")
    require(read_passwords(CONFIG,old)==old_hashes,"credencial anterior divergente")
    if old==new:
        runtime.verify(old,old_hashes)
        return {"status":"done","changed":False}
    runtime.verify(old,old_hashes);runtime.preflight(old,new)
    transaction=history/job;transaction.mkdir(mode=0o700);directory(transaction,private=True)
    value={"status":"preparing","old":old,"new":new};marker=transaction/"lifecycle.json"
    journal(marker,value,initial=True)
    try:
        runtime.switch(old,new,old_hashes,new_hashes,transaction/"forward")
        runtime.verify(new,new_hashes);runtime.admin_unchanged()
        commit_registry(state,old,new)
        journal(marker,{**value,"status":"done"})
        return {"status":"done","changed":True}
    except BaseException as error:
        try:
            runtime.restore(old,new,old_hashes,new_hashes,transaction/"rollback")
            runtime.verify(old,old_hashes);runtime.admin_unchanged()
            current=read_registry(state);require(current in (old,new),"inventario SFTP incerto")
            if current==new:commit_registry(state,new,old)
            journal(marker,{**value,"status":"rolled_back"})
        except BaseException as rollback:
            journal(marker,{**value,"status":"review"})
            raise RuntimeError("SFTP misto exige revisao; nao repetir") from rollback
        raise RuntimeError("SFTP misto recusado; configuracao anterior restaurada") from error


class Runtime:
    """Fixed paths and scoped service; no calls on import."""
    admin_users=None
    admin_before=None

    def verify(self,records,hashes):
        verify_actual(CONFIG,UNITS,PAM,records,hashes)
        system.verify_runtime(records)
        if records:verify_live(records)
        return True

    def preflight(self,old,new):
        from hosting_runtime import available_memory
        if new:require(available_memory()>=384*1024,"margem de memoria SFTP insuficiente")
        if old:system.assert_idle()
        if any(r["method"]=="password" for r in old+new):
            verify_policy()
            self.admin_users=sorted({r["user"] for r in old+new if r["method"]=="password"})
            self.admin_before=admin_snapshot(self.admin_users)
        old_users={r["user"] for r in old}
        for site in system.sites(new):
            if site.user not in old_users:require_revoked(site)

    def admin_unchanged(self):
        if self.admin_before is not None:
            require(admin_snapshot(self.admin_users)==self.admin_before,"SSH administrativo alterado")

    def switch(self,old,new,old_hashes,new_hashes,transaction):
        system.stopped_service(old,disable=not new)
        old_sites=system.sites(old);new_sites=system.sites(new)
        old_users={s.user for s in old_sites};new_users={s.user for s in new_sites}
        for site in old_sites:system.stop_mount(site,check_mount(site))
        for site in new_sites:
            if site.user not in old_users:system.ensure_new_chroot(site)
        apply(old,new,old_hashes,new_hashes,transaction,config=CONFIG,units=UNITS,pam=PAM,
              stopped=system.require_stopped,verify_candidate=verify_candidate)
        system.reload()
        if new:
            prepare_hostkey(confirm=True)
            for site in new_sites:system.start_mount(site)
            system.start_service(new)
        for site in old_sites:
            if site.user not in new_users:system.remove_empty_chroot(site)

    def restore(self,old,new,old_hashes,new_hashes,transaction):
        try:verify_actual(CONFIG,UNITS,PAM,old,old_hashes);current=old
        except (OSError,RuntimeError,ValueError):verify_actual(CONFIG,UNITS,PAM,new,new_hashes);current=new
        service_state=system.state(system.SERVICE)
        if service_state=="active":
            require(bool(current),"daemon inesperado");system.stopped_service(current,disable=not old)
        elif service_state=="failed":
            require(bool(current),"daemon externo");system.ctl("stop",system.SERVICE)
            if not old:system.ctl("disable",system.SERVICE)
        else:require(service_state in {"inactive","unknown"},"daemon em transicao")
        system.require_stopped()
        old_sites=system.sites(old);new_sites=system.sites(new)
        all_sites={s.user:s for s in old_sites+new_sites};old_users={s.user for s in old_sites}
        for site in all_sites.values():
            target=system.CHROOT/site.user/"public"
            if mount_record(mountinfo(),target) is not None:system.stop_mount(site,check_mount(site))
        if current==new and new!=old:
            if not old and current:system.ctl("disable",system.SERVICE)
            apply(new,old,new_hashes,old_hashes,transaction,config=CONFIG,units=UNITS,pam=PAM,
                  stopped=system.require_stopped,verify_candidate=verify_candidate)
        system.reload()
        for site in all_sites.values():
            chroot=system.CHROOT/site.user
            if site.user in old_users:
                if not os.path.lexists(chroot):system.ensure_new_chroot(site)
                else:root_dir(chroot);root_dir(chroot/"public");require(not any((chroot/"public").iterdir()),"chroot nao vazio")
                system.start_mount(site)
            elif os.path.lexists(chroot):system.remove_empty_chroot(site)
        if old:prepare_hostkey(confirm=True);system.start_service(old)
        return self.verify(old,old_hashes)


def mutate_locked(slug,fingerprint,method,credential,job,*,confirm=False,require_ready=False):
    """Only a trusted caller already holding maintenance/account locks.

    The direct disposable QA smoke uses this entry to keep both locks for
    its entire fixture, never during a real user mutation from the queue.
    """
    require(confirm is True and type(require_ready) is bool and os.geteuid()==0 and isinstance(job,str) and JOB.fullmatch(job)
            and isinstance(fingerprint,str) and FP.fullmatch(fingerprint) and method in {None,"key","password"}
            and ((method is None)==(credential is None)),"confirmacao root obrigatoria")
    from site_publication_inventory import load
    target,_,_=load(slug);identity=live_identity(slug);site,uid,gid=identity
    require(target.fingerprint==fingerprint and site==target.site,"inventario alterado")
    if not os.path.lexists(STATE):
        directory(STATE.parent);STATE.mkdir(mode=0o700);STATE.chmod(0o700);sync_directory(STATE.parent)
    directory(STATE,private=True)
    old=verify_identities(read_registry(STATE),live_identity)
    require(live_identity(slug)==identity,"conta mudou")
    old_hashes=read_passwords(CONFIG,old);new_hashes=dict(old_hashes)
    new_hashes.pop(site.user,None)
    if method=="password":
        if require_ready:
            from site_sftp_password_ready import check
            require(check() is True,"SFTP senha ainda nao homologado")
        verify_policy()
        credential=decrypt(credential,slug,fingerprint)  # bound ciphertext, never clear password
        new_hashes[site.user]=credential
    new=change(old,site,uid,gid,method,credential)
    return coordinator(STATE,old,new,old_hashes,new_hashes,job,Runtime())


def mutate(slug,fingerprint,method,credential,job,*,confirm=False,require_ready=False):
    require(confirm is True and type(require_ready) is bool and os.geteuid()==0 and isinstance(job,str) and JOB.fullmatch(job)
            and isinstance(fingerprint,str) and FP.fullmatch(fingerprint) and method in {None,"key","password"}
            and ((method is None)==(credential is None)),"confirmacao root obrigatoria")
    from activate_hosting_site import LOCK
    from provision_site_account import state_lock
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        try:
            from site_backup_active_request import require_clear
            require_clear()
            return mutate_locked(slug,fingerprint,method,credential,job,confirm=confirm,require_ready=require_ready)
        finally:os.close(account)
    finally:os.close(fd)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("action",choices=("grant-key","grant-password","revoke"))
    p.add_argument("slug");p.add_argument("fingerprint");p.add_argument("job");p.add_argument("--confirm",action="store_true")
    a=p.parse_args()
    try:
        method={"grant-key":"key","grant-password":"password","revoke":None}[a.action]
        credential=sys.stdin.read(1025).rstrip("\n") if method else None
        require(credential is None or len(credential)<=1024,"envelope grande")
        result=mutate(a.slug,a.fingerprint,method,credential,a.job,confirm=a.confirm)
        print(json.dumps(result,separators=(",",":")))
    except (OSError,RuntimeError,ValueError,KeyError,subprocess.SubprocessError):
        sys.exit("FALHA SFTP: operacao recusada; consulte estado protegido.")
