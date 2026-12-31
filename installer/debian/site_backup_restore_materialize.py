"""Copy an authenticated private snapshot into an empty same-device candidate.

Run only as exact site UID, under a root-proven isolated restore service with
bounded admission and a pinned source/candidate identity. No live scope
exchange, service or file-mode promotion here. Restore bytes are regenerated
and the canonical manifest digest must match the authenticated archive.
"""
import hashlib,json,os,re,stat
from pathlib import Path
from site_backup_manifest import MAX_FILES,MAX_FILE,MAX_TOTAL,MAX_MANIFEST,safe_path,manifest,file_kind
from site_backup_writer import same
from site_backup_restore_stage import owned_dir
from site_hosting_transaction import require
from site_sqlite import connection
DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC
WRITE=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC
SHA=re.compile(r"[a-f0-9]{64}\Z")

def materialize(source,target,identity,expected,*,guard,max_bytes,source_inode,target_inode):
    uid=identity.get("uid") if type(identity) is dict else None
    require(type(uid) is int and uid>0 and os.geteuid()==uid and callable(guard) and guard() is True
            and type(expected) is str and SHA.fullmatch(expected)
            and type(max_bytes) is int and 0<max_bytes<=MAX_TOTAL,"fronteira de materialização inválida")
    a=os.open(source,DIR);b=None
    try:
        b=os.open(target,DIR);src=owned_dir(a,uid);dst=owned_dir(b,uid)
        require((src.st_dev,src.st_ino)==source_inode and (dst.st_dev,dst.st_ino)==target_inode
                and source_inode!=target_inode and not os.listdir(b),"diretório candidato divergente")
        require(Path(source).resolve()==Path(source) and Path(target).resolve()==Path(target)
                and Path(source) not in Path(target).parents and Path(target) not in Path(source).parents,
                "escopos de cópia sobrepostos")
        scopes=set(os.listdir(a));allowed={"public","data"}|({"app"} if identity["runtime"]!="php" else set())
        require(scopes<=allowed and "public" in scopes and (identity["runtime"]=="php" or "app" in scopes),
                "escopos de restauração divergentes")
        rows=[];dirs=[];total=0
        def copy(pa,pb,name,parts):
            nonlocal total
            require(guard() is True and len(parts)<=16,"prova de materialização perdida")
            relative="/".join(parts);info=os.stat(name,dir_fd=pa,follow_symlinks=False)
            require(info.st_uid==uid and info.st_dev==src.st_dev,"origem de materialização insegura")
            if stat.S_ISDIR(info.st_mode):
                if len(parts)>1:safe_path(relative)
                require(stat.S_IMODE(info.st_mode)==0o700 and len(dirs)<MAX_FILES,"diretório de origem inválido")
                dirs.append(relative)
                os.mkdir(name,0o700,dir_fd=pb);sa=os.open(name,DIR,dir_fd=pa);sb=None
                try:
                    sb=os.open(name,DIR,dir_fd=pb)
                    require(same(info,os.fstat(sa)) and owned_dir(sb,uid).st_dev==dst.st_dev,"diretório mudou")
                    names=sorted(os.listdir(sa));require(len(names)<=MAX_FILES,"diretório extenso")
                    for child in names:copy(sa,sb,child,(*parts,child))
                    require(same(info,os.fstat(sa)),"diretório mudou")
                    os.fsync(sb)
                finally:
                    if sb is not None:os.close(sb)
                    os.close(sa)
            else:
                safe_path(relative)
                require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==1
                        and 0<=info.st_size<=MAX_FILE and len(rows)<MAX_FILES and total+info.st_size<=max_bytes,
                        "arquivo candidato inseguro")
                fd=os.open(name,READ,dir_fd=pa)
                try:
                    require(same(info,os.fstat(fd)),"arquivo de origem mudou")
                    header=os.read(fd,16);os.lseek(fd,0,os.SEEK_SET);kind=file_kind(relative,header)
                    out=os.open(name,WRITE,0o600,dir_fd=pb);count=0;h=hashlib.sha256()
                    with os.fdopen(out,"wb") as stream:
                        while True:
                            require(guard() is True,"prova de materialização perdida")
                            chunk=os.read(fd,65536)
                            if not chunk:break
                            if count==0:require(file_kind(relative,chunk[:16])==kind,"SQLite divergente")
                            count+=len(chunk);require(count<=info.st_size,"origem de materialização mudou")
                            h.update(chunk);stream.write(chunk)
                        stream.flush();os.fsync(stream.fileno())
                        copied=os.fstat(stream.fileno())
                        require(stat.S_ISREG(copied.st_mode) and copied.st_dev==dst.st_dev and copied.st_uid==uid
                                and stat.S_IMODE(copied.st_mode)==0o600 and copied.st_nlink==1 and copied.st_size==count,
                                "cópia divergente")
                    require(count==info.st_size and same(info,os.fstat(fd)),"origem de materialização mudou")
                finally:os.close(fd)
                # Verify actual persisted candidate bytes, not only input hash.
                read=os.open(name,READ,dir_fd=pb)
                try:
                    actual=hashlib.sha256();observed=0
                    while True:
                        require(guard() is True,"prova de materialização perdida")
                        chunk=os.read(read,65536)
                        if not chunk:break
                        observed+=len(chunk);require(observed<=count,"candidato mudou");actual.update(chunk)
                    require(observed==count and actual.hexdigest()==h.hexdigest() and same(copied,os.fstat(read)),"candidato mudou")
                finally:os.close(read)
                if kind=="sqlite-copy":
                    db=connection(Path("/proc/self/fd")/str(pb)/name)
                    try:require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite candidato inválido")
                    finally:db.close()
                rows.append({"path":relative,"size":count,"sha256":h.hexdigest(),"kind":kind});total+=count
            require(same(info,os.stat(name,dir_fd=pa,follow_symlinks=False)),"origem mudou")
            os.fsync(pb)
        for scope in sorted(scopes):copy(a,b,scope,(scope,))
        value=manifest(identity,sorted(rows,key=lambda r:r["path"]),directories=sorted(dirs))
        raw=json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":")).encode("ascii")
        require(len(raw)<=MAX_MANIFEST and hashlib.sha256(raw).hexdigest()==expected
                and same(src,os.fstat(a)) and (os.fstat(b).st_dev,os.fstat(b).st_ino)==target_inode
                and guard() is True,"manifesto materializado divergente")
        os.fsync(b)
        return {"files":len(rows),"total_bytes":total,"manifest_sha256":expected}
    finally:
        if b is not None:os.close(b)
        os.close(a)
