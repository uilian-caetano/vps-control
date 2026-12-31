"""Private per-site application log scope; operations run only as the site UID.

No Nginx master, root writer, system journal or arbitrary path access.  The
runtime integration must separately bind the account and canonical directory
to inventory before invoking this adapter.
"""
import os
import stat
import secrets
from contextlib import contextmanager
from pathlib import Path

from site_hosting_transaction import require
from site_specs import SiteSpec

FILES=frozenset(("php-error.log","python-error.log","application.log"))
MAX_TAIL=64*1024
MAX_FILE=2*1024*1024
RETAIN=512*1024
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
FILE_FLAGS=os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC

def identity(uid,gid):
    require(type(uid) is int and type(gid) is int and uid>0 and gid>0
            and os.geteuid()==uid and os.getegid()==gid,
            "logs exigem o UID/GID exclusivo do site")

def directory(fd,uid,*,private=False):
    info=os.fstat(fd)
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid
            and stat.S_IMODE(info.st_mode)==(0o700 if private else 0o750),
            "diretório de log divergente")
    return info

def regular(fd,uid,gid,*,name):
    info=os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_gid==gid
            and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600,
            "arquivo de log inseguro: "+name)
    return info

@contextmanager
def scope(root,uid,gid,*,initialize=False):
    identity(uid,gid)
    parent=os.open(root,DIR_FLAGS)
    log=None
    try:
        directory(parent,uid)
        if initialize:
            try:os.mkdir("log",0o700,dir_fd=parent)
            except FileExistsError:pass
        log=os.open("log",DIR_FLAGS,dir_fd=parent)
        info=directory(log,uid,private=True)
        require(info.st_gid==gid,"grupo de log divergente")
        if initialize:os.fsync(parent)
        yield log
    finally:
        if log is not None:os.close(log)
        os.close(parent)

def initialize(root,uid,gid):
    with scope(root,uid,gid,initialize=True):
        return True

def file_name(name):
    require(type(name) is str and name in FILES,"log não permitido")
    return name

def tail(root,uid,gid,name,*,limit=MAX_TAIL):
    file_name(name);require(type(limit) is int and 1<=limit<=MAX_TAIL,"limite de leitura inválido")
    with scope(root,uid,gid) as directory_fd:
        try:fd=os.open(name,os.O_RDONLY|FILE_FLAGS,dir_fd=directory_fd)
        except FileNotFoundError:return b""
        try:
            info=regular(fd,uid,gid,name=name)
            os.lseek(fd,max(0,info.st_size-limit),os.SEEK_SET)
            return os.read(fd,limit)
        finally:os.close(fd)

def canonical_root(site):
    require(isinstance(site,SiteSpec),"site inválido")
    return Path(site.root).parent

def path_status(root,uid,gid):
    with scope(root,uid,gid) as log_fd:
        count=0
        # Never read names or files outside the fixed diagnostic allowlist.
        for name in FILES:
            try:fd=os.open(name,os.O_RDONLY|FILE_FLAGS,dir_fd=log_fd)
            except FileNotFoundError:continue
            try:
                info=regular(fd,uid,gid,name=name)
                count+=info.st_size
            finally:os.close(fd)
        return {"status":"ready","bytes":count}


def prepare_file(root,uid,gid,name):
    """Create only an empty private log under the already-bound site identity."""
    file_name(name)
    with scope(root,uid,gid,initialize=True) as log_fd:
        try:fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|FILE_FLAGS,0o600,dir_fd=log_fd)
        except FileExistsError:fd=os.open(name,os.O_RDONLY|FILE_FLAGS,dir_fd=log_fd)
        try:
            regular(fd,uid,gid,name=name)
            os.fsync(log_fd)
        finally:os.close(fd)


def signature(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mode,info.st_mtime_ns,info.st_ctime_ns)


def rotate(root,uid,gid,name):
    """Bound a reopen-per-message log while preserving its most recent bytes.

    Only run for a writer which opens the log for each message, e.g. PHP's
    configured error_log. A long-lived file handler needs its own rotation.
    Return busy if a writer changed the source during the copy. This is
    best-effort retention, not a per-user disk quota.
    """
    file_name(name)
    require(name=="php-error.log","arquivo não homologado para reabertura")
    with scope(root,uid,gid) as log_fd:
        try:source=os.open(name,os.O_RDONLY|FILE_FLAGS,dir_fd=log_fd)
        except FileNotFoundError:return "missing"
        temp=None
        try:
            info=regular(source,uid,gid,name=name)
            if info.st_size<=MAX_FILE:return "within-limit"
            data=os.pread(source,RETAIN,info.st_size-RETAIN)
            if len(data)!=RETAIN:return "busy"
            # Avoid partial first line when truncating the retained tail.
            newline=data.find(b"\n")
            if newline>=0:data=data[newline+1:]
            temp=".rotate-"+secrets.token_hex(16)
            fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|FILE_FLAGS,0o600,dir_fd=log_fd)
            try:
                regular(fd,uid,gid,name=name)
                with os.fdopen(fd,"wb",closefd=False) as out:out.write(data);out.flush();os.fsync(fd)
            finally:os.close(fd)
            current=os.stat(name,dir_fd=log_fd,follow_symlinks=False)
            if signature(current)!=signature(info) or signature(os.fstat(source))!=signature(info):return "busy"
            os.replace(temp,name,src_dir_fd=log_fd,dst_dir_fd=log_fd);temp=None
            os.fsync(log_fd)
            return "rotated"
        finally:
            if temp is not None:
                try:os.unlink(temp,dir_fd=log_fd)
                except FileNotFoundError:pass
            os.close(source)

def omit_ephemeral_log(root_fd,uid,gid):
    """Metadata-only check, for the backup scope boundary; never read logs."""
    top=os.fstat(root_fd)
    info=os.stat("log",dir_fd=root_fd,follow_symlinks=False)
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid and info.st_gid==gid
            and stat.S_IMODE(info.st_mode)==0o700 and top.st_dev==info.st_dev,
            "escopo de diagnóstico inseguro")
    return True

def replace_projection(root,uid,gid,name,data):
    """Write bounded derived diagnostics as site UID, not root.

    Only Python journal projection uses this; app and PHP log files belong
    to their respective writers and must not be overwritten by a collector.
    """
    require(name=="python-error.log" and type(data) is bytes and len(data)<=RETAIN,"projeção inválida")
    with scope(root,uid,gid,initialize=True) as log_fd:
        try:existing=os.open(name,os.O_RDONLY|FILE_FLAGS,dir_fd=log_fd)
        except FileNotFoundError:existing=None
        old=None;temp=None
        try:
            if existing is not None:old=regular(existing,uid,gid,name=name)
            temp=".projection-"+secrets.token_hex(16)
            fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|FILE_FLAGS,0o600,dir_fd=log_fd)
            try:
                regular(fd,uid,gid,name=name)
                with os.fdopen(fd,"wb",closefd=False) as out:out.write(data);out.flush();os.fsync(fd)
            finally:os.close(fd)
            if old is None:
                try:os.stat(name,dir_fd=log_fd,follow_symlinks=False)
                except FileNotFoundError:pass
                else:raise RuntimeError("projeção apareceu antes da publicação")
            else:
                current=os.stat(name,dir_fd=log_fd,follow_symlinks=False)
                require(signature(current)==signature(old) and signature(os.fstat(existing))==signature(old),
                        "projeção anterior mudou")
            os.replace(temp,name,src_dir_fd=log_fd,dst_dir_fd=log_fd);temp=None
            os.fsync(log_fd)
        finally:
            if temp is not None:
                try:os.unlink(temp,dir_fd=log_fd)
                except FileNotFoundError:pass
            if existing is not None:os.close(existing)
