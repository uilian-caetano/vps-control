"""Root-only login-generation lifecycle for the dedicated SFTP worker.

Same site and account locks, canonical credential file, chroots and PAM.
Only the dedicated daemon sees the selected short names. No site, user
account, administrative SSH, external listener, firewall or DNS mutation.
"""
import json,os,pwd,subprocess
from pathlib import Path
from site_hosting_transaction import require,directory,journal
from site_sftp_alias_startup import generation,canonical_names,transition_names,intent,read_generation
from site_sftp_alias_store import Store
from site_sftp_alias_receipt import verify as receipt
from site_sftp_alias_lock_proof import identity,prove
from site_sftp_alias_runtime import release_identity,forward_proof
from site_sftp_mixed_inventory import validate,projection
from site_sftp_mixed_store import read_registry,commit_registry
from site_sftp_password_store import read as read_passwords
from site_sftp_mixed_files import verify_actual,apply
from site_sftp_mixed_sshd import verify_candidate,verify_live
from site_sftp_password_pam import verify_policy,admin_snapshot
from site_sftp_mixed_lifecycle import CONFIG,UNITS,PAM,verify_identities
from site_sftp_identity import STATE,live_identity,require_revoked,check_mount
from site_sftp_lifecycle import histories
from site_sftp_files import manifest
from site_sftp_mount import root_dir,mountinfo,mount_record
from site_sftp_sshd import prepare_hostkey
from site_publication_journal import JOB
from release_compatibility import compatible_pair
import site_sftp_systemd as system

# The first release containing the coordinator, worker and UI is required in
# both active and rollback trees. Until that is true, legacy mode remains.
MINIMUM=285

def ready():
    try:compatible_pair(MINIMUM);return True
    except (OSError,ValueError,RuntimeError,KeyError):return False

def committed(state=STATE):
    path=Path(state)
    if not os.path.lexists(path):return None
    row=Store(path,lambda:False).read()
    if row is None:return None
    require(row["pending"] is None and read_registry(path)==row["committed"]["records"],"login SFTP exige revisão")
    return row["committed"]

class Runtime:
    def __init__(self):self.admin_users=[];self.admin_before=None
    def files(self,g,hashes):
        return verify_actual(CONFIG,UNITS,PAM,g["records"],hashes,alias=g["isolated"])
    def verify(self,g,hashes):
        read_generation(g);require(self.files(g,hashes),"arquivos SFTP divergentes")
        records=g["records"];system.verify_runtime(records,alias=g["isolated"])
        if records:
            verify_live(records)
            if g["isolated"]:require(receipt(g) is True,"daemon de login divergente")
        return True
    def preflight(self,old,new):
        from hosting_runtime import available_memory
        a,b=old["records"],new["records"]
        if b:require(available_memory()>=384*1024,"margem de memoria SFTP insuficiente")
        if a:system.assert_idle(alias=old["isolated"])
        if any(r["method"]=="password" for r in a+b):verify_policy()
        self.admin_users=sorted({r["user"] for r in a+b})
        self.admin_before=admin_snapshot(self.admin_users)
        users={r["user"] for r in a}
        for site in system.sites(b):
            if site.user not in users:require_revoked(site)
        return True
    def admin_unchanged(self):
        require(self.admin_before is not None and admin_snapshot(self.admin_users)==self.admin_before,
                "SSH administrativo alterado")
        return True
    def switch(self,old,new,old_hashes,new_hashes,transaction):
        a,b=old["records"],new["records"]
        system.stopped_service(a,disable=not b,alias=old["isolated"])
        old_sites=system.sites(a);new_sites=system.sites(b)
        old_users={s.user for s in old_sites};new_users={s.user for s in new_sites}
        for site in old_sites:system.stop_mount(site,check_mount(site))
        for site in new_sites:
            if site.user not in old_users:system.ensure_new_chroot(site)
        apply(a,b,old_hashes,new_hashes,transaction,config=CONFIG,units=UNITS,pam=PAM,
              stopped=system.require_stopped,verify_candidate=verify_candidate,
              old_alias=old["isolated"],new_alias=new["isolated"])
        system.reload()
        if b:
            prepare_hostkey(confirm=True)
            for site in new_sites:system.start_mount(site)
            system.start_service(b,alias=new["isolated"])
        for site in old_sites:
            if site.user not in new_users:system.remove_empty_chroot(site)
        return self.verify(new,new_hashes)
    def restore(self,old,new,old_hashes,new_hashes,transaction,pending):
        """Prove exact forward stage or untouched source, then reverse once."""
        a,b=old["records"],new["records"]
        forward=forward_proof(Path(transaction).parent)
        old_manifest,new_manifest=pending["old_manifest"],pending["new_manifest"]
        staged=forward=={"status":"staged","old":old_manifest,"new":new_manifest}
        untouched=forward in ("unstarted",{"status":"rolled_back","old":old_manifest,"new":new_manifest})
        require(staged or untouched,"projeção anterior incerta; revisão necessária")
        current,current_hashes=(new,new_hashes) if staged else (old,old_hashes)
        self.files(current,current_hashes)
        if untouched:
            try:
                self.verify(old,old_hashes)
                old_users={r["user"] for r in a}
                for site in system.sites(b):
                    if site.user not in old_users:require(not os.path.lexists(system.CHROOT/site.user),"chroot novo inesperado")
                return True
            except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):pass
        service_state=system.state(system.SERVICE)
        if service_state=="active":
            # Never stop an unexpected listener or a daemon serving sessions.
            self.verify(current,current_hashes)
            system.stopped_service(current["records"],disable=not a,alias=current["isolated"])
        elif service_state=="failed":
            require(bool(current["records"]) and not system.listeners().strip(),"daemon externo")
            system.ctl("stop",system.SERVICE)
            if not a:system.ctl("disable",system.SERVICE)
        else:require(service_state in {"inactive","unknown"},"daemon em transição")
        system.require_stopped()
        old_sites=system.sites(a);new_sites=system.sites(b)
        all_sites={s.user:s for s in old_sites+new_sites};old_users={s.user for s in old_sites}
        for site in all_sites.values():
            target=system.CHROOT/site.user/"public"
            if mount_record(mountinfo(),target) is not None:system.stop_mount(site,check_mount(site))
        if staged:
            if not a and b:system.ctl("disable",system.SERVICE)
            apply(b,a,new_hashes,old_hashes,transaction,config=CONFIG,units=UNITS,pam=PAM,
                  stopped=system.require_stopped,verify_candidate=verify_candidate,
                  old_alias=new["isolated"],new_alias=old["isolated"])
        else:
            # No fabricated inverse from a candidate which was never staged.
            # Root startup independently reads original forward journal.
            self.files(old,old_hashes)
            transaction.mkdir(mode=0o700);directory(transaction,private=True)
            journal(transaction/"transaction.json",{"status":"source_verified","old":old_manifest,"new":old_manifest},initial=True)
        system.reload()
        for site in all_sites.values():
            chroot=system.CHROOT/site.user
            if site.user in old_users:
                if not os.path.lexists(chroot):system.ensure_new_chroot(site)
                else:root_dir(chroot);root_dir(chroot/"public");require(not any((chroot/"public").iterdir()),"chroot não vazio")
                system.start_mount(site)
            elif os.path.lexists(chroot):system.remove_empty_chroot(site)
        if a:prepare_hostkey(confirm=True);system.start_service(a,alias=old["isolated"])
        return self.verify(old,old_hashes)

def coordinator(state,old,new,old_hashes,new_hashes,job,runtime,*,owner,release,host_names,select_short,prove_owner,registry_read=read_registry,registry_commit=commit_registry,password_read=None):
    """Exact CAS and inverse transaction; injected hooks only for unit tests."""
    old,new=validate(old),validate(new);require(JOB.fullmatch(job),"job inválido")
    state=Path(state);history=histories(state);require(registry_read(state)==old,"registro SFTP alterado")
    if password_read is None:password_read=lambda records:read_passwords(CONFIG,records)
    require(password_read(old)==old_hashes,"credencial anterior divergente")
    require(prove_owner() is True,"locks de login não comprovados")
    store=Store(state,prove_owner);baseline=store.read()
    if baseline is None:
        baseline=store.initialize(old,lambda records:runtime.verify(generation(records,canonical_names(records)),old_hashes))
    require(baseline["pending"] is None and baseline["committed"]["records"]==old,"login SFTP anterior exige revisão")
    before=baseline["committed"]
    names=transition_names(old,new,before["names"],host_names,select_short=select_short)
    after=generation(new,names,isolated=bool(new) or before["isolated"])
    runtime.verify(before,old_hashes)
    if before==after:return {"status":"done","changed":False}
    runtime.preflight(before,after)
    old_manifest=manifest(projection(old,old_hashes,alias=before["isolated"]))
    new_manifest=manifest(projection(new,new_hashes,alias=after["isolated"]))
    proposal=intent(before,after,job,owner,"forward",release,old_manifest,new_manifest)
    transaction=history/job;transaction.mkdir(mode=0o700);directory(transaction,private=True)
    row={"status":"preparing","old":old,"new":new};marker=transaction/"lifecycle.json"
    journal(marker,row,initial=True)
    pending=None
    try:
        pending=store.begin(baseline,proposal,lambda p:p==proposal and registry_read(state)==old
                            and runtime.verify(before,old_hashes) is True)
        runtime.switch(before,after,old_hashes,new_hashes,transaction/"forward")
        runtime.verify(after,new_hashes);runtime.admin_unchanged()
        require(prove_owner() is True,"travas de login mudaram")
        if old!=new:registry_commit(state,old,new)
        store.finish(pending,registry_read(state),lambda p,g:p==proposal and g==after
                     and runtime.verify(after,new_hashes) is True and runtime.admin_unchanged() is True)
        journal(marker,{**row,"status":"done"})
        return {"status":"done","changed":True}
    except BaseException as error:
        if pending is None:
            try:
                require(store.read()==baseline and registry_read(state)==old
                        and runtime.verify(before,old_hashes) is True and prove_owner() is True,
                        "intenção inicial incerta")
                journal(marker,{**row,"status":"rolled_back"})
            except BaseException as rollback:
                journal(marker,{**row,"status":"review"})
                raise RuntimeError("intenção de login exige revisão; não repetir") from rollback
            raise RuntimeError("login SFTP recusado antes da alteração") from error
        try:
            # Only the exact still-pending transaction can roll back. A
            # completed generation or uncertain write is not reversed.
            require(pending is not None and store.read()==pending,"estado de login incerto")
            reverse=store.reverse(pending,lambda p:p==proposal and prove_owner() is True)
            runtime.restore(before,after,old_hashes,new_hashes,transaction/"rollback",reverse["pending"])
            runtime.verify(before,old_hashes);runtime.admin_unchanged()
            current=registry_read(state);require(current in (old,new),"registro SFTP incerto")
            if current!=old:registry_commit(state,new,old)
            store.finish(reverse,registry_read(state),lambda p,g:g==before and runtime.verify(before,old_hashes) is True
                         and runtime.admin_unchanged() is True)
            journal(marker,{**row,"status":"rolled_back"})
        except BaseException as rollback:
            journal(marker,{**row,"status":"review"})
            raise RuntimeError("login SFTP exige revisão; não repetir") from rollback
        raise RuntimeError("login SFTP recusado; configuração anterior restaurada") from error

def mutate(state,old,new,old_hashes,new_hashes,job,*,select_short=None):
    require(os.geteuid()==0 and ready(),"login curto exige duas releases compatíveis")
    owner=identity(os.getpid());require(prove(owner) is True,"travas de login não comprovadas")
    verify_identities(old,live_identity);verify_identities(new,live_identity)
    release=release_identity();hosts={r.pw_name for r in pwd.getpwall()}
    return coordinator(state,old,new,old_hashes,new_hashes,job,Runtime(),owner=owner,release=release,
                       host_names=hosts,select_short=select_short,prove_owner=lambda:prove(owner))
