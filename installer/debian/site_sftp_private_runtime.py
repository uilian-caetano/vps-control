"""Site-bound read-only SFTP downloads; only the root worker may publish.

The app retains its writable private data/log directories. Site UID generates
bounded exports via fixed child stream; root never traverses live site files.
"""
import os,stat,select,time,subprocess,shutil
from pathlib import Path
from site_hosting_transaction import require
from site_sftp_private_frames import read_header,receive
from site_sftp_private_scope import check_names,MAX_TOTAL
from site_sftp_private_projection import (manifest,seal,read_sealed,verify_tree,
    publish_initial,withdraw,remove_sealed,check_parent,sync)
from site_sftp_plan import ROOT
from site_sftp_identity import live_identity,check_mount
from site_publication_inventory import load
from site_sftp_alias_coordinator import committed
from site_sftp_external_runtime import locks,stable_local
from site_sftp_alias_lock_proof import file_ids,lock_rows
from site_backup_active_request import require_clear
from site_backup_child import spawn,terminate,trusted_entry,APP
from site_publication_journal import JOB
from hosting_runtime import available_memory
from site_removal_quarantine import no_nested_mounts
from site_sftp_mount import mountinfo
from site_sftp_systemd import assert_idle

CHROOT=Path(ROOT)
STAGING=CHROOT/'.private-staging'
CAP=MAX_TOTAL
CHILD='installer/debian/site_sftp_private_child.py'

class Deadline:
    def __init__(self,fd,guard,seconds=100):
        self.fd=fd;self.guard=guard;self.end=time.monotonic()+seconds
    def read(self,n):
        require(type(n) is int and 0<n<=65536 and self.guard() is True,'fronteira de stream perdida')
        remaining=self.end-time.monotonic()
        require(remaining>0,'tempo de exporte esgotado')
        ready,_,_=select.select([self.fd],[],[],min(remaining,5))
        while not ready:
            remaining=self.end-time.monotonic()
            require(remaining>0 and self.guard() is True,'tempo/fronteira de exporte esgotado')
            ready,_,_=select.select([self.fd],[],[],min(remaining,5))
        return os.read(self.fd,n)

def staging_root():
    check_parent(CHROOT,0o755)
    if not os.path.lexists(STAGING):
        STAGING.mkdir(mode=0o700);os.chown(STAGING,0,0)
    check_parent(STAGING,0o700);no_nested_mounts(STAGING,mountinfo())
    return STAGING

def known_chroot(site,uid,gid):
    chroot=CHROOT/site.user;check_parent(chroot,0o755)
    require(set(os.listdir(chroot)) in ({'public'},{'public','private'}),'chroot de exporte divergente')
    check_mount(site)
    if os.path.lexists(chroot/'private'):
        no_nested_mounts(chroot/'private',mountinfo())
        return chroot,read_sealed(chroot/'private',site=site.slug,uid=uid,gid=gid)
    return chroot,None

def metadata(site,uid,gid):
    chroot,old=known_chroot(site,uid,gid)
    if old is None:return None
    return {'files':len(old['receipt']['entries']),'bytes':old['receipt']['bytes'],
            'created_at':int((chroot/'private'/'.manifest.json').stat().st_mtime)}

def safe_partial(path):
    # Only the root-created, job-specific stage under a root-private parent.
    # The reader writes root-owned bytes; no site process gets this path.
    p=Path(path);check_parent(STAGING,0o700)
    require(p.parent==STAGING and JOB.fullmatch(p.name) and p.resolve()==p,'stage parcial divergente')
    i=p.lstat();require(stat.S_ISDIR(i.st_mode) and i.st_uid==0 and not i.st_mode&0o022,'stage parcial inseguro')
    no_nested_mounts(p,mountinfo())
    require(shutil.rmtree.avoids_symlink_attacks,'remoção de stage não segura')
    shutil.rmtree(p);sync(STAGING)

def refresh(site,uid,gid,job,guard,*,cap=CAP):
    require(guard() is True and type(cap) is int and 0<cap<=CAP and JOB.fullmatch(job),'pedido de exporte inválido')
    base=staging_root();require(not any(base.iterdir()),"stage privado anterior exige revisão");chroot,old=known_chroot(site,uid,gid)
    stage=base/job;previous=base/(job+'-old')
    require(not os.path.lexists(stage) and not os.path.lexists(previous),'stage anterior exige revisão')
    require(available_memory()>=384*1024 and shutil.disk_usage(base).free>=2*cap+64*1024*1024
            and shutil.disk_usage('/tmp').free>=cap+16*1024*1024,'capacidade insuficiente para exporte')
    stage.mkdir(mode=0o700);sync(base)
    child=None;sealed=None;published=False;withdrawn=None
    try:
        entry=trusted_entry(APP,CHILD)
        child=spawn((uid,gid),(),('/usr/bin/python3','-I','-B',entry,site.slug,str(uid),str(gid),str(cap)),
                    limit=cap,stdout=subprocess.PIPE)
        stream=Deadline(child.stdout.fileno(),guard)
        catalog=read_header(stream)
        require(type(catalog) is dict and set(catalog)=={'databases','logs'},'catálogo do filho divergente')
        dbs,logs=check_names(catalog['databases'],catalog['logs'])
        require(catalog=={'databases':dbs,'logs':logs},'catálogo não canônico')
        fd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:receipt=receive(stream,fd,dbs,logs,max_bytes=cap,guard=guard)
        finally:os.close(fd)
        require(child.wait(timeout=5)==0 and guard() is True,'filho de exporte recusado')
        child.stdout.close();child=None
        sealed=manifest(site.slug,uid,gid,dbs,logs,receipt)
        seal(stage,sealed,guard=guard)
        require(known_chroot(site,uid,gid)==(chroot,old),'projeção anterior mudou')
        assert_idle(alias=True)
        if old is not None:
            withdrawn=withdraw(chroot,previous,site=site.slug,uid=uid,gid=gid,guard=guard)
            require(withdrawn==old,'projeção anterior divergente')
        publish_initial(stage,chroot,sealed,guard=guard);published=True
        require(known_chroot(site,uid,gid)==(chroot,sealed),'projeção publicada não comprovada')
        if withdrawn is not None:remove_sealed(previous,withdrawn,guard=guard)
        return True
    except BaseException:
        if child is not None:
            terminate(child)
            if child.stdout is not None:child.stdout.close()
        # A new candidate was never published, or its exact move failed.
        # If prior root-owned view was withdrawn, restore only proven exact
        # prior generation with intact locks. Unknown state is not overwritten.
        if not published and withdrawn is not None and not os.path.lexists(chroot/'private') and guard() is True:
            publish_initial(previous,chroot,withdrawn,guard=guard)
        if os.path.lexists(stage) and guard() is True:safe_partial(stage)
        raise

def clear(site,uid,gid,job,guard):
    require(guard() is True and JOB.fullmatch(job),'pedido de limpeza inválido')
    chroot,old=known_chroot(site,uid,gid)
    if old is None:return False
    base=staging_root();require(not any(base.iterdir()),'stage privado anterior exige revisão')
    assert_idle(alias=True)
    path=base/(job+'-clear')
    m=withdraw(chroot,path,site=site.slug,uid=uid,gid=gid,guard=guard)
    require(m==old,'projeção divergente')
    return remove_sealed(path,m,guard=guard)

def apply(slug,fingerprint,action,job,*,confirm=False):
    require(confirm is True and action in {'private-refresh','private-clear'} and JOB.fullmatch(job),'confirmação root obrigatória')
    with locks() as native:
        require_clear()
        target,_,_=load(slug);site,uid,gid=live_identity(slug)
        require(target.fingerprint==fingerprint and target.site==site,'inventário mudou')
        generation=committed()
        require(generation is not None and generation['isolated'] and
                any(r['slug']==slug and r['uid']==uid and r['gid']==gid and r['user']==site.user for r in generation['records']),'site sem acesso SFTP confirmado')
        require(stable_local(generation) is True,'SFTP local não confirmado');assert_idle(alias=True)
        last=[0.0]
        def guard():
            now=time.monotonic()
            if now-last[0]>=0.25:
                require(file_ids()==native,'locks de exporte mudaram')
                lock_rows(Path('/proc/locks').read_text(),os.getpid(),native)
                require_clear()
                require(committed()==generation,'geração mudou durante exporte')
                last[0]=now
            return True
        changed=refresh(site,uid,gid,job,guard) if action=='private-refresh' else clear(site,uid,gid,job,guard)
        require(guard() is True and stable_local(generation) is True,'estado SFTP divergente após exporte')
        return {'status':'done','changed':bool(changed)}
