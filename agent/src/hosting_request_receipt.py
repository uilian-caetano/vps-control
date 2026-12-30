"""Read one exact bounded hosting request; retire only its verified inode.

Caller holds the shared dispatch lock through publication, verifies queue and
root-owned private state directory, and creates a root result marker before
executing any action. Agent-owned payloads never become trusted result files.
"""
import hashlib,json,os,stat,tempfile,time
from pathlib import Path

def identity(info):
    return (info.st_dev,info.st_ino,info.st_uid,info.st_gid,info.st_mode,
            info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def read_exact(path,uid,validate,*,ttl=900,now=None):
    path=Path(path)
    now=time.time() if now is None else now
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as source:
        before=os.fstat(source.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=uid or before.st_nlink!=1
            or before.st_mode&0o077 or not 0<before.st_size<=8192 or not 0<=now-before.st_mtime<=ttl):
            raise ValueError("invalid hosting request")
        payload=source.read(8193)
        after=os.fstat(source.fileno())
        if len(payload)!=before.st_size or identity(before)!=identity(after) or identity(after)!=identity(path.lstat()):
            raise ValueError("hosting request changed")
    params=json.loads(payload)
    if not validate(params):raise ValueError("invalid hosting contract")
    return params,{"identity":identity(after),"sha256":hashlib.sha256(payload).hexdigest()}

def retire(path,receipt,private,*,owner=0):
    """Retire only the verified request under the shared dispatch lock.

    systemd ReadWritePaths can be separate bind mounts, so moving the
    request to /var/lib/.../retired can fail EXDEV. Instead, create an
    exclusive root-only folder in the queue mount and pin its directory FD.
    The agent can rename the parent entry but cannot edit its contents.
    Maintain an independent root-owned receipt marker; on divergence, keep
    the quarantined entry and marker, never delete an unverified file.
    """
    path=Path(path);private=Path(private)
    if (type(receipt) is not dict or set(receipt)!={"identity","sha256"}
        or type(receipt["identity"]) is not tuple or len(receipt["identity"])!=9):
        raise ValueError("invalid request receipt")
    root=private.lstat()
    if (private.resolve()!=private or not stat.S_ISDIR(root.st_mode) or root.st_uid!=owner
        or stat.S_IMODE(root.st_mode)!=0o700):
        raise ValueError("insecure request retirement")
    marker=private/path.name
    marker.mkdir(mode=0o700)
    queue=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    folder=None;handle=None
    try:
        folder=Path(tempfile.mkdtemp(prefix=".backup-retire-",dir=path.parent))
        handle=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        entry=os.fstat(handle)
        if entry.st_uid!=owner or stat.S_IMODE(entry.st_mode)!=0o700:
            raise ValueError("insecure queue retirement folder")
        # Durable marker does not contain request content or credentials.
        with (marker/"receipt.json").open("x") as out:
            json.dump({"queue_entry":folder.name,"device":entry.st_dev,"inode":entry.st_ino},out)
            out.flush();os.fchmod(out.fileno(),0o600);os.fsync(out.fileno())
        for parent in (marker,private):
            fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:os.fsync(fd)
            finally:os.close(fd)
        os.rename(path.name,"request",src_dir_fd=queue,dst_dir_fd=handle)
        info=os.stat("request",dir_fd=handle,follow_symlinks=False)
        expected=receipt["identity"]
        # Rename can change ctime. All other original fields must match.
        if identity(info)[:-1]!=expected[:-1]:raise ValueError("replacement preserved for review")
        fd=os.open("request",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=handle)
        with os.fdopen(fd,"rb") as source:
            before=os.fstat(source.fileno())
            if identity(before)[:-1]!=expected[:-1]:raise ValueError("request identity diverged")
            payload=source.read(8193)
            if identity(os.fstat(source.fileno()))!=identity(before) or len(payload)!=before.st_size or hashlib.sha256(payload).hexdigest()!=receipt["sha256"]:
                raise ValueError("request bytes diverged")
        os.unlink("request",dir_fd=handle);os.fsync(handle)
        current=os.stat(folder.name,dir_fd=queue,follow_symlinks=False)
        if (current.st_dev,current.st_ino)!=(entry.st_dev,entry.st_ino):raise ValueError("retirement folder moved")
        os.rmdir(folder.name,dir_fd=queue);os.fsync(queue)
        (marker/"receipt.json").unlink();marker.rmdir()
        fd=os.open(private,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)
        return True
    finally:
        if handle is not None:os.close(handle)
        os.close(queue)
