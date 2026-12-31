"""Disable one verified Certbot renewal, preserving all certificate material.

Caller holds the panel maintenance lock and the native Certbot locks for the
entire removal transaction. No deletion or revocation of live/archive keys.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import stat

from site_hosting_transaction import directory,require,sync_directory,digest,journal,create
from site_specs import SiteSpec


def lineage_paths(candidate):
    site=SiteSpec(candidate["slug"],candidate["domains"][0]);slug=site.slug
    name="vps-control-"+slug
    live="/etc/letsencrypt/live/"+name;archive="/etc/letsencrypt/archive/"+name
    root="/var/lib/vps-control-acme/challenges/"+slug
    require(candidate["lineage"]==live and candidate["webroot"]==root,"linhagem divergente")
    return name,live,archive,root


def renewal_matches(candidate,config):
    name,live,archive,root=lineage_paths(candidate)
    expected={"archive_dir":archive,**{key:live+"/"+key+".pem" for key in ("cert","chain","fullchain","privkey")}}
    require(set(config)==set(expected)|{"version","renewalparams"} and all(config[k]==v for k,v in expected.items()),"renovacao externa ou divergente")
    params=config["renewalparams"]
    require(isinstance(params,dict) and set(params)<={"account","authenticator","webroot_path","server","key_type","webroot_map"}
            and params.get("authenticator")=="webroot" and params.get("webroot_path")==[root]
            and params.get("webroot_map")=={name:root for name in candidate["domains"]},"metodo ou dominio de renovacao divergente")
    return True


@contextmanager
def certbot_locks():
    """Acquire Certbot's own nonblocking locks; never stop global renewal."""
    from certbot._internal.lock import lock_dir
    from certbot.errors import LockError
    locks=[]
    try:
        for path in map(Path,("/etc/letsencrypt","/var/lib/letsencrypt","/var/log/letsencrypt")):
            directory(path)
            lock=path/".certbot.lock"
            if os.path.lexists(lock):
                info=lock.lstat();require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600,"trava Certbot insegura")
            try:locks.append(lock_dir(str(path)))
            except LockError:raise RuntimeError("Certbot em uso; tente novamente depois") from None
        yield
    finally:
        for lock in reversed(locks):lock.release()


def read_renewal(path,*,source=False):
    # Certbot itself writes root-owned 0644 renewal metadata on Debian.
    # Accept that mode only for the canonical source, never private backups.
    require(type(source) is bool,"tipo de renovacao invalido")
    modes=(0o600,0o644) if source else (0o600,)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and stat.S_IMODE(info.st_mode) in modes and 0<info.st_size<=16384,"arquivo renovacao inseguro")
        data=os.read(fd,16385);require(len(data)==info.st_size,"renovacao alterada")
        return data,info
    finally:os.close(fd)


def verify_renewal(candidate,*,renewal_dir=Path("/etc/letsencrypt/renewal")):
    from configobj import ConfigObj
    name,_,_,_=lineage_paths(candidate);directory(renewal_dir)
    path=renewal_dir/(name+".conf");data,info=read_renewal(path,source=True)
    config=ConfigObj(data.decode("utf-8").splitlines(),interpolation=False,raise_errors=True)
    renewal_matches(candidate,config)
    return path,data,info


def disable_renewal(candidate,backup,*,renewal_dir=Path("/etc/letsencrypt/renewal")):
    """Copy exact renewal metadata into root-private history, then unlink source.

    Verify certificate lineage separately before calling. Hold certbot_locks
    throughout. The backup folder is unique and private; live/archive stay.
    """
    backup=Path(backup);directory(backup,private=True)
    path,data,info=verify_renewal(candidate,renewal_dir=renewal_dir)
    saved=backup/"renewal.conf";record=backup/"renewal.json"
    require(not os.path.lexists(saved) and not os.path.lexists(record),"destino de renovacao ocupado")
    value={"slug":candidate["slug"],"status":"preparing","sha256":digest(data),"inode":info.st_ino}
    journal(record,value,initial=True)
    try:
        current,same=read_renewal(path,source=True)
        require(current==data and (same.st_dev,same.st_ino,same.st_mode)==(info.st_dev,info.st_ino,info.st_mode),"renovacao mudou")
        # The worker's systemd sandbox can mount /etc and /var/lib as
        # separate writable bind boundaries, even with the same st_dev.
        # A durable, byte-exact private copy avoids cross-mount rename.
        create(saved,data,0o600);sync_directory(backup)
        check,after=read_renewal(saved)
        require(check==data and (after.st_dev,after.st_ino)!=(info.st_dev,info.st_ino),"backup renovacao divergente")
        journal(record,{**value,"status":"copied","backup_inode":after.st_ino})
        current,same=read_renewal(path,source=True)
        require(current==data and (same.st_dev,same.st_ino,same.st_mode)==(info.st_dev,info.st_ino,info.st_mode),"renovacao mudou antes de desativar")
        path.unlink();sync_directory(renewal_dir)
        check,final=read_renewal(saved)
        require(not os.path.lexists(path) and check==data and (final.st_dev,final.st_ino)==(after.st_dev,after.st_ino),"desativacao nao comprovada")
        journal(record,{**value,"status":"disabled","backup_inode":after.st_ino})
    except BaseException:
        journal(record,{**value,"status":"review"});raise
    return "disabled"


def failed_rename_boundary(candidate,backup,*,renewal_dir=Path("/etc/letsencrypt/renewal")):
    """Accept only an untouched legacy rename failure, never uncertain copy."""
    from site_hosting_tls_transaction import read_record
    backup=Path(backup);directory(backup,private=True)
    path,data,info=verify_renewal(candidate,renewal_dir=renewal_dir)
    record=backup/"renewal.json"
    require(not os.path.lexists(backup/"renewal.conf") and read_record(record)=={
        "slug":candidate["slug"],"status":"review","sha256":digest(data),"inode":info.st_ino
    },"renovacao ja alterada ou incerta")
    archived=backup/"renewal.failed.json"
    require(not os.path.lexists(archived),"renovacao ja teve nova tentativa")
    return record,archived


def verified_renewal_retry_boundary(candidate,backup,*,renewal_dir=Path("/etc/letsencrypt/renewal")):
    """Resume only when the original renewal source is demonstrably intact.

    The older rename attempt saved no copy; newer attempts may have made an
    exact durable copy but failed before unlink. Both require the same
    original inode/digest. A missing source or altered backup is refused.
    """
    from site_hosting_tls_transaction import read_record
    backup=Path(backup);directory(backup,private=True)
    _,data,info=verify_renewal(candidate,renewal_dir=renewal_dir)
    record=backup/"renewal.json";saved=backup/"renewal.conf"
    archived=backup/"renewal.failed.json";archived_copy=backup/"renewal.failed.conf"
    require(not os.path.lexists(archived) and not os.path.lexists(archived_copy),"renovacao ja teve nova tentativa")
    if not os.path.lexists(record):
        require(not os.path.lexists(saved),"backup sem diario de renovacao")
        return None,None,None
    require(read_record(record)=={"slug":candidate["slug"],"status":"review","sha256":digest(data),"inode":info.st_ino},
            "renovacao ja alterada ou incerta")
    if not os.path.lexists(saved):return record,archived,None
    copied,copied_info=read_renewal(saved)
    require(copied==data and (copied_info.st_dev,copied_info.st_ino)!=(info.st_dev,info.st_ino),
            "backup renovacao anterior divergente")
    return record,archived,(saved,archived_copy)
