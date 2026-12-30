"""Durable coordinator for QA-only SFTP key grant/rotation/revocation.

The privileged entry point permits fixed loopback resources only, verifies the
DB/site manifest again under maintenance/account locks, and never starts or
changes administrative SSH. Failed/interrupted state requires review; no replay.
"""
import argparse,fcntl,json,os,sqlite3,stat,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_sftp_registry import validate
from site_sftp_store import read_registry,commit_registry,read_bytes
from site_sftp_identity import STATE,live_identity,requested_change,require_revoked
from site_hosting_transaction import require,directory,journal,sync_directory
from site_publication_journal import JOB
from site_sftp_plan import HOSTKEY,mount_unit
from site_sftp_files import verify_actual,apply_files
from site_sftp_sshd import verify_candidate,prepare_hostkey
from site_sftp_mount import mountinfo,mount_record,root_dir
from site_sftp_identity import check_mount
import site_sftp_systemd as system

CONFIG=Path(HOSTKEY).parent
UNITS=system.UNIT_ROOT


def histories(state):
    state=Path(state);directory(state,private=True);history=state/'transactions'
    if not os.path.lexists(history):history.mkdir(mode=0o700);sync_directory(state)
    directory(history,private=True)
    for folder in history.iterdir():
        directory(folder,private=True);require(JOB.fullmatch(folder.name),'historico SFTP invalido')
        value=json.loads(read_bytes(folder/'lifecycle.json',0o600))
        require(isinstance(value,dict) and value.get('status') in {'done','rolled_back'},'operacao SFTP anterior requer revisao')
    return history


def coordinator(state,old,new,job,runtime):
    """Persist intent before changing runtime; registry commits only after proof."""
    old,new=validate(old),validate(new);require(JOB.fullmatch(job),'job invalido')
    state=Path(state);history=histories(state);require(read_registry(state)==old,'inventario SFTP alterado')
    if old==new:return {'status':'done','changed':False}
    runtime.verify(old);runtime.preflight(old,new)
    transaction=history/job;transaction.mkdir(mode=0o700);directory(transaction,private=True)
    value={'status':'preparing','old':old,'new':new};marker=transaction/'lifecycle.json';journal(marker,value,initial=True)
    try:
        runtime.switch(old,new,transaction/'forward')
        runtime.verify(new)
        commit_registry(state,old,new)
        journal(marker,{**value,'status':'done'})
        return {'status':'done','changed':True}
    except BaseException as error:
        try:
            runtime.restore(old,new,transaction/'rollback')
            runtime.verify(old)
            current=read_registry(state)
            require(current in (old,new),'inventario SFTP incerto')
            if current==new:commit_registry(state,new,old)
            journal(marker,{**value,'status':'rolled_back'})
        except BaseException as rollback:
            journal(marker,{**value,'status':'review'});raise RuntimeError('SFTP requer revisao; nao repetir') from rollback
        raise RuntimeError('operacao SFTP recusada; configuracao anterior restaurada') from error


class Runtime:
    def verify(self,records):
        verify_actual(CONFIG,UNITS,records);return system.verify_runtime(records)

    def preflight(self,old,new):
        from hosting_runtime import available_memory
        if new:require(available_memory()>=384*1024,'margem de memoria SFTP insuficiente')
        if old:system.assert_idle()
        old_users={r['user'] for r in old}
        for site in system.sites(new):
            if site.user not in old_users:require_revoked(site)

    def switch(self,old,new,transaction):
        system.stopped_service(old,disable=not new)
        old_sites=system.sites(old);new_sites=system.sites(new);old_users={s.user for s in old_sites};new_users={s.user for s in new_sites}
        for site in old_sites:system.stop_mount(site,check_mount(site))
        for site in new_sites:
            if site.user not in old_users:system.ensure_new_chroot(site)
        apply_files(old,new,transaction,config=CONFIG,units=UNITS,stopped=system.require_stopped,verify_candidate=verify_candidate)
        system.reload()
        if new:
            prepare_hostkey(confirm=True)
            for site in new_sites:system.start_mount(site)
            system.start_service(new)
        for site in old_sites:
            if site.user not in new_users:system.remove_empty_chroot(site)

    def restore(self,old,new,transaction):
        # Determine exact known file projection first. Never overwrite drift.
        try:verify_actual(CONFIG,UNITS,old);current=old
        except (OSError,RuntimeError):verify_actual(CONFIG,UNITS,new);current=new
        service_state=system.state(system.SERVICE)
        if service_state=='active':
            require(bool(current),'daemon inesperado');system.stopped_service(current,disable=not old)
        elif service_state=='failed':
            require(bool(current),'daemon externo');system.ctl('stop',system.SERVICE)
            if not old:system.ctl('disable',system.SERVICE)
        else:require(service_state in {'inactive','unknown'},'daemon em transicao; revisao')
        system.require_stopped()
        old_sites=system.sites(old);new_sites=system.sites(new)
        all_sites={s.user:s for s in old_sites+new_sites};old_users={s.user for s in old_sites}
        for site in all_sites.values():
            target=system.CHROOT/site.user/'public'
            if mount_record(mountinfo(),target) is not None:system.stop_mount(site,check_mount(site))
        if current==new and new!=old:
            if not old and current:system.ctl('disable',system.SERVICE)
            apply_files(new,old,transaction,config=CONFIG,units=UNITS,stopped=system.require_stopped,verify_candidate=verify_candidate)
        system.reload()
        for site in all_sites.values():
            chroot=system.CHROOT/site.user
            if site.user in old_users:
                if not os.path.lexists(chroot):system.ensure_new_chroot(site)
                else:root_dir(chroot);root_dir(chroot/'public');require(not any((chroot/'public').iterdir()),'chroot nao vazio')
                system.start_mount(site)
            elif os.path.lexists(chroot):system.remove_empty_chroot(site)
        if old:prepare_hostkey(confirm=True);system.start_service(old)
        return self.verify(old)


def mutate(slug,fingerprint,key,job,*,confirm=False):
    require(confirm is True and os.geteuid()==0 and JOB.fullmatch(job),'confirmacao root obrigatoria')
    from activate_hosting_site import LOCK
    from provision_site_account import state_lock
    from site_publication_inventory import load
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd);require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,'trava insegura')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        try:
            from site_backup_active_request import require_clear
            require_clear()
            target,_,_=load(slug);identity=live_identity(slug)
            if not os.path.lexists(STATE):directory(STATE.parent);STATE.mkdir(mode=0o700);STATE.chmod(0o700);sync_directory(STATE.parent)
            directory(STATE,private=True);old=read_registry(STATE)
            new=requested_change(old,target,fingerprint,identity,key,live_identity)
            return coordinator(STATE,old,new,job,Runtime())
        finally:os.close(account)
    finally:os.close(fd)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('grant','revoke'));parser.add_argument('slug');parser.add_argument('fingerprint');parser.add_argument('job');parser.add_argument('--confirm',action='store_true');args=parser.parse_args()
    payload=sys.stdin.read(501) if args.action=='grant' else None
    if payload is not None:require(len(payload)<=500,'chave publica grande');payload=payload.rstrip('\n')
    result=mutate(args.slug,args.fingerprint,payload,args.job,confirm=args.confirm);print(json.dumps(result,separators=(',',':')))


if __name__=='__main__':
    try:main()
    except (OSError,RuntimeError,ValueError,KeyError,sqlite3.Error,subprocess.SubprocessError):sys.exit('FALHA: ciclo SFTP recusado; consulte diario protegido')
