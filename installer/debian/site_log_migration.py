"""Exact PHP pool/journal migration for existing sites; no user files written.

A protected journal contains two canonical pool digests and original/new HTTP
records. Recovery only restores the old exact pool and journal, never replays
the activation or touches DNS, TLS, site content or administrative services.
"""
import hashlib,os,re,stat
from pathlib import Path
from site_specs import SiteSpec
from site_hosting_transaction import require,directory,check_file,journal,digest,create
from site_hosting_tls_transaction import read_record,check_private_backup
from site_backup_active_maintenance import replace_exact

ROOT=Path("/var/lib/vps-control-hosting/log-migrations")
PHASES={"preparing","done","rolled_back","review"}
FINGERPRINT=re.compile(r"[a-f0-9]{64}\Z")

def records(site,workers,http,*,new_workers=None):
    require(isinstance(site,SiteSpec) and not site.local and type(workers) is int and workers in {1,2},"perfil PHP inválido")
    key="etc/php/8.4/fpm/pool.d/vps-site-"+site.slug+".conf"
    if new_workers is None:
        old=site.fpm_pool(workers=workers).encode("ascii")
        new=site.fpm_pool(workers=workers,private_logs=True).encode("ascii")
    else:
        require(type(new_workers) is int and new_workers in {1,2} and workers!=new_workers,
                "limite PHP inválido")
        # Preserve the exact existing logging variant; never adopt a
        # manually edited pool or implicitly change its logging behavior.
        require(type(http) is dict and type(http.get("files")) is dict,"diário HTTP inválido")
        variants=[private for private in (False,True)
                  if http["files"].get(key)==digest(site.fpm_pool(workers=workers,private_logs=private).encode("ascii"))]
        require(len(variants)==1,"pool anterior sem variante canônica")
        old=site.fpm_pool(workers=workers,private_logs=variants[0]).encode("ascii")
        new=site.fpm_pool(workers=new_workers,private_logs=variants[0]).encode("ascii")
    require(type(http) is dict and set(http)=={"slug","domains","status","enabled","files"}
            and http["slug"]==site.slug and http["status"]=="active"
            and type(http["files"]) is dict and http["files"].get(key)==digest(old),"pool anterior divergente")
    following={**http,"files":{**http["files"],key:digest(new)}}
    return old,new,following

def row_for(site,fingerprint,workers,http,status,*,new_workers=None):
    require(type(fingerprint) is str and FINGERPRINT.fullmatch(fingerprint) and status in PHASES,"migração inválida")
    old,new,following=records(site,workers,http,new_workers=new_workers)
    value={"slug":site.slug,"fingerprint":fingerprint,"workers":workers,"status":status,
            "old":http,"new":following,"old_pool":digest(old),"new_pool":digest(new)}
    if new_workers is not None:value["new_workers"]=new_workers
    return value

def pending(root=ROOT):
    root=Path(root)
    if not os.path.lexists(root):return False
    directory(root,private=True)
    paths=list(root.iterdir());require(len(paths)<=128,"histórico de logs extenso")
    blocked=False
    for path in paths:
        require(re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",path.name),"histórico de logs divergente")
        directory(path,private=True)
        row=read_record(path/"transaction.json")
        require(type(row) is dict and row.get("slug")==path.name and row.get("status") in PHASES,"diário de logs inválido")
        blocked|=row["status"] in {"review","preparing"}
    return blocked

def observed(pool,http_path,old,new,row):
    try:check_file(pool,old);pool_version="old"
    except (OSError,RuntimeError,ValueError):check_file(pool,new);pool_version="new"
    current=read_record(http_path)
    require(current in (row["old"],row["new"]),"diário HTTP mudou")
    return pool_version,"old" if current==row["old"] else "new"

def restore(site,pool,http_path,folder,row,*,boundary,syntax,reload,verify):
    how=row.get("new_workers")
    old,new,following=records(site,row["workers"],row["old"],new_workers=how)
    require(row==row_for(site,row["fingerprint"],row["workers"],row["old"],row["status"],new_workers=how)
            and row["status"] in {"preparing","review"} and boundary() is True,"retomada de logs divergente")
    check_private_backup(folder/"old-pool.conf",old)
    pool_version,http_version=observed(pool,http_path,old,new,row)
    if pool_version=="new":replace_exact(pool,new,old)
    if http_version=="new":journal(http_path,row["old"])
    syntax();reload()
    require(observed(pool,http_path,old,new,row)==("old","old") and verify() is True,"pool antigo inconclusivo")
    journal(folder/"transaction.json",{**row,"status":"rolled_back"})
    return True

def apply(site,fingerprint,workers,pool,http_path,folder,*,boundary,syntax,reload,verify,new_workers=None):
    """Call only under the root shared maintenance and account locks."""
    folder=Path(folder);directory(folder.parent,private=True)
    http=read_record(http_path);old,new,following=records(site,workers,http,new_workers=new_workers)
    require(boundary() is True and verify() is True and not os.path.lexists(folder),"migração de logs exige revisão")
    check_file(pool,old);folder.mkdir(mode=0o700)
    create(folder/"old-pool.conf",old,0o600)
    row=row_for(site,fingerprint,workers,http,"preparing",new_workers=new_workers)
    journal(folder/"transaction.json",row,initial=True)
    try:
        require(boundary() is True and observed(pool,http_path,old,new,row)==("old","old"),"estado de logs mudou")
        replace_exact(pool,old,new)
        syntax();reload()
        journal(http_path,following)
        require(observed(pool,http_path,old,new,row)==("new","new") and verify() is True,"ativação de logs inconclusiva")
        journal(folder/"transaction.json",{**row,"status":"done"})
        return True
    except BaseException as error:
        try:restore(site,pool,http_path,folder,row,boundary=boundary,syntax=syntax,reload=reload,verify=verify)
        except BaseException as recovery:
            journal(folder/"transaction.json",{**row,"status":"review"})
            raise RuntimeError("migração de logs exige recuperação") from recovery
        raise RuntimeError("migração de logs recusada; pool anterior restaurado") from error
