"""Read-only exact post-exchange verification under the site UID."""
import hashlib,json,os,pwd,stat,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_backup_manifest import MAX_FILES,MAX_FILE,MAX_MANIFEST,MAX_TOTAL,safe_path,manifest
from site_backup_writer import same
from site_backup_stream_worker import validate,gate
from site_backup_restore_materialize import DIR,READ
from site_sqlite import connection
from site_hosting_transaction import require

def verify(root,identity,receipt,scopes,*,guard,live_inode,site_gid,www_gid):
    uid=identity["uid"]
    require(os.geteuid()==uid and os.getegid()==site_gid and type(uid) is int and uid>0
            and type(scopes) is list and scopes==sorted(set(scopes)) and guard() is True,
            "verificação de restauração exige UID exato")
    allowed={"public","data"}|({"app"} if identity["runtime"]!="php" else set())
    require(set(scopes)<=allowed and "public" in scopes and (identity["runtime"]=="php" or "app" in scopes),
            "escopos restaurados inválidos")
    top=os.open(root,DIR)
    try:
        info=os.fstat(top)
        require((info.st_dev,info.st_ino)==live_inode and info.st_uid==uid
                and info.st_gid==www_gid and stat.S_IMODE(info.st_mode)==0o750,
                "raiz restaurada divergente")
        require(set(os.listdir(top))&{"public","data","app"}==set(scopes),"escopos restaurados divergentes")
        rows=[];dirs=[];total=0
        def walk(parent,name,parts):
            nonlocal total
            require(guard() is True and len(parts)<=16,"fronteira restaurada perdeu prova")
            rel="/".join(parts)
            if len(parts)>1:safe_path(rel)
            node=os.stat(name,dir_fd=parent,follow_symlinks=False);is_dir=stat.S_ISDIR(node.st_mode)
            public=parts[0]=="public";gid=www_gid if public else site_gid
            mode=(0o750 if is_dir else 0o640) if public else (0o700 if is_dir else 0o600)
            require(node.st_dev==info.st_dev and node.st_uid==uid and node.st_gid==gid and stat.S_IMODE(node.st_mode)==mode,
                    "metadados de restauração divergentes")
            if is_dir:
                dirs.append(rel);require(len(dirs)<=MAX_FILES,"diretórios restaurados extensos")
                fd=os.open(name,DIR,dir_fd=parent)
                try:
                    require(same(node,os.fstat(fd)),"diretório restaurado mudou")
                    children=sorted(os.listdir(fd));require(len(children)<=MAX_FILES,"diretório restaurado extenso")
                    for child in children:walk(fd,child,(*parts,child))
                    require(same(node,os.fstat(fd)),"diretório restaurado mudou")
                finally:os.close(fd)
            else:
                require(stat.S_ISREG(node.st_mode) and node.st_nlink==1 and 0<=node.st_size<=MAX_FILE
                        and len(rows)<MAX_FILES and total+node.st_size<=receipt["total_bytes"]<=MAX_TOTAL,
                        "arquivo restaurado inseguro")
                fd=os.open(name,READ,dir_fd=parent);h=hashlib.sha256();count=0
                kind="sqlite-copy" if rel.endswith(".sqlite3") else "file"
                try:
                    require(same(node,os.fstat(fd)),"arquivo restaurado mudou")
                    while True:
                        require(guard() is True,"fronteira restaurada perdeu prova")
                        chunk=os.read(fd,65536)
                        if not chunk:break
                        if count==0:require(chunk.startswith(b"SQLite format 3\x00")==(kind=="sqlite-copy"),"SQLite restaurado divergente")
                        count+=len(chunk);require(count<=node.st_size,"arquivo restaurado mudou");h.update(chunk)
                    require(count==node.st_size and same(node,os.fstat(fd)),"arquivo restaurado mudou")
                finally:os.close(fd)
                if kind=="sqlite-copy":
                    db=connection(Path("/proc/self/fd")/str(parent)/name)
                    try:require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite restaurado inválido")
                    finally:db.close()
                rows.append({"path":rel,"size":count,"sha256":h.hexdigest(),"kind":kind});total+=count
            require(same(node,os.stat(name,dir_fd=parent,follow_symlinks=False)),"entrada restaurada mudou")
        for scope in scopes:walk(top,scope,(scope,))
        raw=json.dumps(manifest(identity,sorted(rows,key=lambda r:r["path"]),directories=sorted(dirs)),
                       ensure_ascii=True,sort_keys=True,separators=(",",":")).encode("ascii")
        result={"files":len(rows),"total_bytes":total,"manifest_sha256":hashlib.sha256(raw).hexdigest()}
        require(len(raw)<=MAX_MANIFEST and result==receipt and same(info,os.fstat(top)) and guard() is True,
                "manifesto após troca divergente")
        return result
    finally:os.close(top)

def main():
    try:
        import grp
        require(len(sys.argv)==8 and all(len(x)<=1024 for x in sys.argv[1:]),"pedido de verificação inválido")
        identity=json.loads(sys.argv[1]);job=sys.argv[2];receipt=json.loads(sys.argv[3]);scopes=json.loads(sys.argv[4])
        target=validate(identity,job,int(sys.argv[5]));account=pwd.getpwnam(target.user)
        require(os.geteuid()==account.pw_uid and set(os.getgroups())<={account.pw_gid},"UID restaurado divergente")
        require(os.write(1,b"ready\n")==6,"recibo inicial interrompido")
        verified=verify(Path(target.root).parent,identity,receipt,scopes,guard=gate(3),
                        live_inode=(int(sys.argv[6]),int(sys.argv[7])),site_gid=account.pw_gid,www_gid=grp.getgrnam("www-data").gr_gid)
        raw=(json.dumps(verified,separators=(",",":"))+"\n").encode("ascii")
        require(len(raw)<=256 and os.write(1,raw)==len(raw),"recibo de verificação interrompido")
        return 0
    except BaseException:
        sys.stderr.write("Verificação restaurada recusada.\n");return 1
if __name__=="__main__":sys.exit(main())
