"""Serialize the shared hosting queue across separate systemd workers.

No new suffix: existing updater/component/site maintenance queue guards still
see the same hosting requests. Caller validates root-owned result directory,
agent queue directory and the exact request contract. No worker executes a
request assigned to the other identity. Held through result publication.
"""
import contextlib,fcntl,os,stat
from pathlib import Path

LOCK=Path("/run/lock/vps-control-hosting-dispatch.lock")
BACKUP_ACTIONS=frozenset(("backup-site-plan","backup-site-apply","backup-site-key-plan","backup-site-key-apply","backup-site-list","backup-site-verify-plan","backup-site-verify-apply","backup-site-restore-plan","backup-site-restore-apply"))

def destination(params):
    if not isinstance(params,dict) or not isinstance(params.get("action"),str):
        raise ValueError("invalid hosting request")
    return "backup" if params["action"] in BACKUP_ACTIONS else "hosting"

@contextlib.contextmanager
def exclusive(path=LOCK,*,uid=0):
    fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,0o600)
    try:
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=uid or info.st_nlink!=1
                or stat.S_IMODE(info.st_mode)!=0o600):
            raise ValueError("unsafe hosting dispatch lock")
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:yield True
    finally:os.close(fd)

def dispatch(path,uid,role,*,reader,processor,invalid,lock=LOCK,lock_uid=0):
    """Independently read and validate once under lock; do not reopen params.

    A normal worker owns invalid requests; dedicated backup never clears
    unknown requests. A processor must accept this exact parsed object,
    verify root result markers, and maintain existing shared operation locks.
    """
    if role not in ("hosting","backup"):raise ValueError("invalid dispatch role")
    with exclusive(lock,uid=lock_uid) as acquired:
        if not acquired:return "busy"
        try:params=reader(path,uid)
        except (OSError,ValueError,RuntimeError):
            if role=="hosting":invalid(path);return "invalid"
            return "other"
        if destination(params)!=role:return "other"
        processor(path,uid,params)
        return "processed"
