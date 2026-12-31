"""Read a bounded private upload by fixed ID and hash, never by user path.

The root-owned parent is provisioned separately; PHP may only write the
panel-owned uploads directory. No file is created or removed by this reader.
"""
import hashlib,os,re,stat,time
from pathlib import Path
from site_python_bundle import MAX_ARCHIVE,read_bundle

ROOT=Path('/var/lib/vps-control-python-intake')
ID=re.compile(r'[a-f0-9]{32}\Z')
SHA=re.compile(r'[a-f0-9]{64}\Z')
TTL=15*60


def identity(info):
    return (info.st_dev,info.st_ino,info.st_uid,info.st_gid,info.st_mode,info.st_nlink,
            info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def directory(fd,uid,gid,mode):
    info=os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=uid or info.st_gid!=gid or stat.S_IMODE(info.st_mode)!=mode:
        raise ValueError('diretorio de ingresso inseguro')


def read_upload(upload_id,digest,panel_uid,panel_gid,*,root=ROOT,owner_uid=0,now=None):
    """Resolve only a permitted root/child/file. Return validated immutable bytes manifest."""
    if (not isinstance(upload_id,str) or not ID.fullmatch(upload_id) or not isinstance(digest,str) or not SHA.fullmatch(digest)
            or type(panel_uid) is not int or panel_uid<=0 or type(panel_gid) is not int or panel_gid<=0):
        raise ValueError('pedido de upload invalido')
    now=time.time() if now is None else now
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    rootfd=os.open(root,flags)
    try:
        directory(rootfd,owner_uid,panel_gid,0o710)
        childfd=os.open('uploads',flags,dir_fd=rootfd)
        try:
            directory(childfd,panel_uid,panel_gid,0o700)
            fd=os.open(upload_id+'.zip',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=childfd)
            try:
                before=os.fstat(fd)
                if (not stat.S_ISREG(before.st_mode) or before.st_uid!=panel_uid or before.st_gid!=panel_gid or before.st_nlink!=1
                        or stat.S_IMODE(before.st_mode)!=0o600 or not 0<before.st_size<=MAX_ARCHIVE or not 0<=now-before.st_mtime<=TTL):
                    raise ValueError('upload privado inseguro ou expirado')
                with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(MAX_ARCHIVE+1)
                after=os.fstat(fd)
                # Re-open by filename only to verify that the name still points
                # to the exact file read. No symlink following or untrusted paths.
                current=os.stat(upload_id+'.zip',dir_fd=childfd,follow_symlinks=False)
                if identity(before)!=identity(after) or identity(before)!=identity(current) or len(raw)!=before.st_size:
                    raise ValueError('arquivo alterado durante a leitura')
                if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('hash do upload divergente')
                return read_bundle(raw)
            finally:os.close(fd)
        finally:os.close(childfd)
    finally:os.close(rootfd)
