"""Managed PHP diagnostics migration adapter (not invoked until approved).
The root coordinator modifies only the exact FPM pool and HTTP state journal.
"""
import fcntl,os,stat,subprocess,uuid
from pathlib import Path
from site_hosting_transaction import require,directory,check_file,check_link,sync_directory
from site_hosting_tls_transaction import read_record,check_private_backup
from site_publication_inventory import load
from site_hosting_plan import match_http_plan
from site_removal_public import resources,expected_dns
from site_backup_active_runtime import published_runtime_health
from site_backup_active_request import pending as active_backup_pending
from site_log_migration import ROOT,pending,apply,restore,row_for,records
from site_log_scope import omit_ephemeral_log
from provision_site_account import state_lock,manifest_path,read_manifest,verify
import activate_hosting_site as hosting

def locked(action):
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava de manutenção insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(not active_backup_pending(),"recuperação de backup pendente")
        from site_removal_renewal import certbot_locks
        with certbot_locks():return action()
    finally:os.close(fd)

def site_target(slug,fingerprint):
    target,state,occupied=load(slug)
    require(state=="active" and target.runtime=="php" and not target.site.local
            and target.fingerprint==fingerprint,"site PHP ativo ou inventário divergente")
    return target,occupied

def prepare_logs(site):
    # Called with global maintenance lock, before the account lock: child
    # independently verifies its own account and drops uid/gid before I/O.
    subprocess.run(["/usr/bin/python3","-I","-B",str(Path(__file__).resolve().parent/"site_log_cli.py"),
                    site.slug,"prepare","php-error.log","--confirm"],
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=15)

def boundary_for(target,occupied,ips,account,*,check_logs=True):
    site=target.site
    def boundary():
        current,current_occupied=site_target(site.slug,target.fingerprint)
        require(current==target and current_occupied==occupied and hosting.read_ips()==ips
                and read_manifest(manifest_path(site.slug))==account,"inventário mudou")
        verify(site,account)
        if check_logs:
            fd=os.open(Path(site.root).parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:require(omit_ephemeral_log(fd,account["uid"],account["gid"]),"log privado divergente")
            finally:os.close(fd)
        return True
    return boundary

def verify_for(target,occupied,ips,boundary):
    def proof():
        require(boundary() is True,"fronteira de logs mudou")
        hosting.services()
        value=resources(target,ips,occupied)
        return published_runtime_health(target.site.slug,value)
    return proof

def reload_php():
    hosting.run("/usr/bin/systemctl","reload","php8.4-fpm.service")

def paths(site):
    return Path("/etc/php/8.4/fpm/pool.d")/("vps-site-"+site.slug+".conf"),hosting.STATE/(site.slug+".json"),ROOT/site.slug

def archive_previous(folder,site,fingerprint,http):
    # A later adjustment may follow a completed log activation or an
    # earlier concurrency change. Retain the complete old journal only if
    # the precise current generation and canonical variant still match.
    if not os.path.lexists(folder):return
    directory(folder,private=True)
    previous=read_record(folder/"transaction.json")
    require(previous.get("status") in {"done","rolled_back"}
            and previous.get("fingerprint")==fingerprint
            and previous==row_for(site,fingerprint,previous["workers"],previous["old"],previous["status"],
                                  new_workers=previous.get("new_workers"))
            and http==previous["new" if previous["status"]=="done" else "old"]
            and {p.name for p in folder.iterdir()}=={"old-pool.conf","transaction.json"},
            "histórico PHP exige revisão")
    old,_,_=records(site,previous["workers"],previous["old"],new_workers=previous.get("new_workers"))
    check_private_backup(folder/"old-pool.conf",old)
    history=ROOT.parent/"log-migrations-retained"
    history.mkdir(mode=0o700,exist_ok=True);directory(history,private=True)
    require(len(list(history.iterdir()))<128,"histórico PHP extenso")
    dest=history/(site.slug+"."+uuid.uuid4().hex)
    require(not os.path.lexists(dest),"histórico PHP ocupado")
    folder.rename(dest);sync_directory(history);sync_directory(ROOT)

def resize(slug,fingerprint,new_workers):
    """Explicit authenticated profile change: preserve files, UID and logging.
    Increasing concurrency must meet the same admission rule as publication;
    reduction never changes any other pool or lowers its safety reserve.
    """
    require(os.geteuid()==0 and type(new_workers) is int and new_workers in {1,2},"limite PHP inválido")
    def action():
        require(not pending(),"recuperação de configuração PHP pendente")
        account_fd=state_lock()
        try:
            target,occupied=site_target(slug,fingerprint);site=target.site
            account=read_manifest(manifest_path(slug));verify(site,account)
            ips=hosting.read_ips();pool,http_path,folder=paths(site);http=read_record(http_path)
            candidate,workers=match_http_plan(site,list(target.names),ips,expected_dns(target,ips),occupied,http,status="active")
            body=candidate["files"]["etc/php/8.4/fpm/pool.d/"+pool.name].encode("ascii")
            private=body==site.fpm_pool(workers=workers,private_logs=True).encode("ascii")
            boundary=boundary_for(target,occupied,ips,account,check_logs=private)
            proof=verify_for(target,occupied,ips,boundary)
            require(proof() is True,"runtime publicado não comprovado")
            if workers==new_workers:return True
            if new_workers>workers:
                from hosting_runtime import available_memory,mixed_capacity
                count,limits,optional=hosting.hosting_capacity_budget(ips)
                mixed_capacity(available_memory(),count+new_workers-workers,limits,optional_mib=optional)
            if not os.path.lexists(ROOT):ROOT.mkdir(mode=0o700)
            directory(ROOT,private=True)
            archive_previous(folder,site,fingerprint,http)
            return apply(site,fingerprint,workers,pool,http_path,folder,boundary=boundary,
                         syntax=hosting.syntax,reload=reload_php,verify=proof,new_workers=new_workers)
        finally:os.close(account_fd)
    return locked(action)

def enable(slug,fingerprint):
    """Explicit verified caller; migrate only an existing canonical PHP site."""
    require(os.geteuid()==0,"root obrigatório")
    def action():
        require(not pending(),"recuperação de logs pendente")
        target,occupied=site_target(slug,fingerprint);site=target.site
        prepare_logs(site)
        account_fd=state_lock()
        try:
            account=read_manifest(manifest_path(slug));verify(site,account)
            ips=hosting.read_ips();boundary=boundary_for(target,occupied,ips,account)
            proof=verify_for(target,occupied,ips,boundary)
            require(proof() is True,"runtime publicado não comprovado")
            pool,http_path,folder=paths(site);http=read_record(http_path)
            candidate,workers=match_http_plan(site,list(target.names),ips,expected_dns(target,ips),occupied,http,status="active")
            body=candidate["files"]["etc/php/8.4/fpm/pool.d/"+pool.name].encode("ascii")
            if body==site.fpm_pool(workers=workers,private_logs=True).encode("ascii"):return True
            if not os.path.lexists(ROOT):ROOT.mkdir(mode=0o700)
            directory(ROOT,private=True)
            archive_previous(folder,site,target.fingerprint,http)
            return apply(site,fingerprint,workers,pool,http_path,folder,boundary=boundary,
                         syntax=hosting.syntax,reload=reload_php,verify=proof)
        finally:os.close(account_fd)
    return locked(action)

def recover_all():
    """Recover exact old canonical pool after interrupted activation.
    Returns true when a recovery was needed, not whether it succeeded.
    """
    if not pending():return False
    def action():
        directory(ROOT,private=True)
        account_fd=state_lock()
        try:
            for folder in sorted(ROOT.iterdir()):
                row=read_record(folder/"transaction.json")
                if row["status"] not in {"preparing","review"}:continue
                target,occupied=site_target(row["slug"],row["fingerprint"]);site=target.site
                account=read_manifest(manifest_path(site.slug));verify(site,account)
                ips=hosting.read_ips()
                # Recovery uses the original log variant, not a newly
                # created site log. Legacy log-enable rows always require it.
                old,_,_=records(site,row["workers"],row["old"],new_workers=row.get("new_workers"))
                check_logs=row.get("new_workers") is None or old==site.fpm_pool(workers=row["workers"],private_logs=True).encode("ascii")
                boundary=boundary_for(target,occupied,ips,account,check_logs=check_logs)
                proof=verify_for(target,occupied,ips,boundary)
                pool,http_path,expected_folder=paths(site);require(folder==expected_folder,"histórico de logs divergente")
                # Both journal variants must be exact known canonical records.
                for record in (row["old"],row["new"]):
                    match_http_plan(site,list(target.names),ips,expected_dns(target,ips),occupied,record,status="active")
                require(row==row_for(site,target.fingerprint,row["workers"],row["old"],row["status"],new_workers=row.get("new_workers")),"diário de migração divergente")
                restore(site,pool,http_path,folder,row,boundary=boundary,syntax=hosting.syntax,reload=reload_php,verify=proof)
            return True
        finally:os.close(account_fd)
    return locked(action)
