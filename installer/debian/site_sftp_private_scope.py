"""capture only named site SQLite snapshots and log tails.

The privileged adapter must independently verify committed identity, held locks,
capacity, canonical source and a brand-new protected staging directory. This
module runs as the site UID/GID; it does not publish, mount, or read as root.
"""
import os, stat, time, re
from pathlib import Path
from site_hosting_transaction import require
from site_sqlite import reserve, regular, connection, MAX_BYTES
from site_log_scope import FILES, tail, MAX_TAIL
DATABASE=re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,47}\.(?:sqlite3|sqlite|db)\Z")
MAX_DATABASES=16
MAX_TOTAL=MAX_BYTES
DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC

def check_names(dbs,logs):
    require(type(dbs) is list and len(dbs)<=MAX_DATABASES and all(type(x) is str and DATABASE.fullmatch(x) for x in dbs)
            and len(set(dbs))==len(dbs),"seleção SQLite inválida")
    require(type(logs) is list and len(logs)<=len(FILES) and all(type(x) is str and x in FILES for x in logs)
            and len(set(logs))==len(logs),"seleção de logs inválida")
    return sorted(dbs),sorted(logs)

def owned_directory(fd,uid,gid,mode):
    i=os.fstat(fd)
    require(stat.S_ISDIR(i.st_mode) and i.st_uid==uid and i.st_gid==gid and stat.S_IMODE(i.st_mode)==mode,"diretório de exporte inseguro")
    return i

def key(i):return (i.st_dev,i.st_ino,i.st_uid,i.st_gid,stat.S_IMODE(i.st_mode),None if stat.S_ISDIR(i.st_mode) else i.st_nlink)

def bounded_copy(source,target,cap):
    require(type(cap) is int and 0<cap<=MAX_BYTES,"limite SQLite inválido")
    reserve(target)
    try:
        src=connection(source)
        try:
            dst=connection(target,"rw")
            try:
                page_size=src.execute("PRAGMA page_size").fetchone()[0]
                page_count=src.execute("PRAGMA page_count").fetchone()[0]
                require(page_size*page_count<=cap,"banco excede capacidade")
                deadline=time.monotonic()+15
                def progress(status,remaining,total):
                    require(time.monotonic()<deadline and total*page_size<=cap,"snapshot excedeu capacidade/tempo")
                src.backup(dst,pages=64,progress=progress,sleep=0.05)
                require(dst.execute("PRAGMA quick_check").fetchall()==[("ok",)],"snapshot inválido")
            finally:dst.close()
        finally:src.close()
        regular(target)
        require(target.lstat().st_size<=cap,"snapshot excedeu capacidade")
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def capture(root,stage,uid,gid,dbs,logs,*,guard,max_bytes):
    dbs,logs=check_names(dbs,logs)
    require(type(uid) is int and uid>0 and type(gid) is int and gid>0 and os.geteuid()==uid and os.getegid()==gid
            and type(max_bytes) is int and 0<max_bytes<=MAX_TOTAL and callable(guard) and guard() is True,"identidade/capacidade inválida")
    root,stage=Path(root),Path(stage)
    require(root.is_absolute() and stage.is_absolute() and root.resolve()==root and stage.resolve()==stage
            and root!=stage and root not in stage.parents and stage not in root.parents,"caminhos de exporte inválidos")
    base=os.open(root,DIR); dest=None; data=None; result=[]; total=0
    try:
        b=os.fstat(base)
        require(b.st_uid==uid and stat.S_IMODE(b.st_mode)==0o750,"raiz do site divergente")
        dest=os.open(stage,DIR); d=owned_directory(dest,uid,gid,0o700)
        require(not os.listdir(dest),"staging deve estar vazio")
        if dbs:
            data=os.open("data",DIR,dir_fd=base)
            owned_directory(data,uid,gid,0o700)
        for folder in ("data","logs"):
            os.mkdir(folder,0o700,dir_fd=dest)
        for name in dbs:
            require(guard() is True,"fronteira perdida")
            filename=name
            src=Path("/proc/self/fd")/str(data)/filename
            i=os.stat(filename,dir_fd=data,follow_symlinks=False)
            regular(src)
            require(i.st_gid==gid and i.st_dev==b.st_dev and key(src.lstat())==key(i),"SQLite fora do escopo")
            db=connection(src)
            try:
                pages=db.execute("PRAGMA page_count").fetchone()[0]
                size=db.execute("PRAGMA page_size").fetchone()[0]
                require(pages*size<=max_bytes-total,"limite de exporte SQLite")
            finally:db.close()
            target=Path("/proc/self/fd")/str(dest)/"data"/filename
            bounded_copy(src,target,max_bytes-total)
            after=os.stat(filename,dir_fd=data,follow_symlinks=False)
            require(key(after)==key(i),"SQLite substituído")
            copied=target.lstat()
            require(stat.S_ISREG(copied.st_mode) and copied.st_uid==uid and copied.st_gid==gid
                    and stat.S_IMODE(copied.st_mode)==0o600 and copied.st_size<=max_bytes-total,"cópia divergente")
            total+=copied.st_size;result.append(("data/"+filename,copied.st_size))
        for name in logs:
            require(guard() is True,"fronteira perdida")
            require(key(root.lstat())==key(b),"raiz alterada")
            blob=tail(root,uid,gid,name,limit=min(MAX_TAIL,max_bytes-total)) if total<max_bytes else None
            require(blob is not None and len(blob)<=max_bytes-total,"limite de exporte logs")
            target=Path("/proc/self/fd")/str(dest)/"logs"/name
            fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
            with os.fdopen(fd,"wb") as f:
                f.write(blob);f.flush();os.fsync(f.fileno())
            total+=len(blob);result.append(("logs/"+name,len(blob)))
        require(guard() is True and key(root.lstat())==key(b) and key(stage.lstat())==key(d),"fronteira final perdida")
        os.fsync(dest)
        return {"entries":result,"bytes":total}
    finally:
        if data is not None:os.close(data)
        if dest is not None:os.close(dest)
        os.close(base)
