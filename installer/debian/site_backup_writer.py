"""Create a bounded archive from a verified, quiescent UID-owned snapshot.

This is a writer, not a live-site backup worker or a restore endpoint. The
caller must prepare separate consistent SQLite backup copies, hold the site's
private quiescent boundary, and pipe output directly to an authenticated
encryption stage. No root file content access or arbitrary escaping paths.
"""
import hashlib,json,os,stat,zipfile
from site_backup_manifest import (NAME,MAX_FILES,MAX_FILE,MAX_TOTAL,MAX_MANIFEST,
                                  manifest,safe_path,sqlite_scope,file_kind)
from site_hosting_transaction import require

SCOPES=('public','app','data')

def same(a,b):
    return (a.st_dev,a.st_ino,a.st_mode,a.st_uid,a.st_gid,a.st_nlink,a.st_size,a.st_mtime_ns,a.st_ctime_ns)==(
            b.st_dev,b.st_ino,b.st_mode,b.st_uid,b.st_gid,b.st_nlink,b.st_size,b.st_mtime_ns,b.st_ctime_ns)

def info_for(name):
    # Reproducible regular archive entry; live ownership/modes never become
    # extraction instructions; restore must independently assign target UID.
    info=zipfile.ZipInfo(name);info.create_system=3;info.external_attr=(stat.S_IFREG|0o600)<<16
    info.compress_type=zipfile.ZIP_DEFLATED
    return info

def write_snapshot(source,output,identity,*,guard,sqlite_copies,extended_sqlite=False):
    uid=identity.get('uid') if type(identity) is dict else None
    require(type(uid) is int and uid>0 and os.geteuid()==uid,'backup exige UID isolado do site')
    require(callable(guard) and guard() is True,'snapshot não comprovado')
    require(type(extended_sqlite) is bool and type(sqlite_copies) is set and all(safe_path(p)==p and sqlite_scope(p)
            and (p.endswith('.sqlite3') or extended_sqlite) for p in sqlite_copies),
            'inventário de cópias SQLite inválido')
    root=os.open(source,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        top=os.fstat(root)
        require(stat.S_ISDIR(top.st_mode) and top.st_uid==uid and stat.S_IMODE(top.st_mode)==0o700,'snapshot privado inseguro')
        scopes=set(os.listdir(root));allowed={'public','data'}|({'app'} if identity.get('runtime')!='php' else set())
        require(scopes<=allowed and 'public' in scopes,'snapshot fora do escopo')
        rows=[];dirs=[];total=0
        with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=False) as z:
            def walk(parent,name,parts):
                nonlocal total,dirs
                path='/'.join(parts)
                require(guard() is True,'snapshot deixou de ser comprovado')
                require(len(parts)<=16,'profundidade de snapshot excedida')
                node=os.stat(name,dir_fd=parent,follow_symlinks=False)
                mode=stat.S_IMODE(node.st_mode)
                require(node.st_dev==top.st_dev and node.st_uid==uid and not mode&0o022 and not mode&0o7000,
                        'entrada insegura no snapshot')
                if stat.S_ISDIR(node.st_mode):
                    if len(parts)>1:safe_path(path)
                    dirs.append(path);require(len(dirs)<=MAX_FILES,'diretórios demais no snapshot')
                    fd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
                    try:
                        require(same(node,os.fstat(fd)),'snapshot mudou')
                        names=sorted(os.listdir(fd))
                        require(len(names)<=MAX_FILES,'diretório muito grande')
                        for child in names:walk(fd,child,(*parts,child))
                        require(same(node,os.fstat(fd)),'snapshot mudou')
                    finally:os.close(fd)
                else:
                    safe_path(path)
                    require(stat.S_ISREG(node.st_mode) and node.st_nlink==1 and 0<=node.st_size<=MAX_FILE
                            and len(rows)<MAX_FILES and total+node.st_size<=MAX_TOTAL,'arquivo inseguro ou excede limite')
                    kind='sqlite-copy' if path in sqlite_copies else 'file'
                    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
                    try:
                        require(same(node,os.fstat(fd)),'snapshot mudou')
                        count=0;h=hashlib.sha256()
                        with z.open(info_for(path),'w') as out:
                            while True:
                                require(guard() is True,'snapshot deixou de ser comprovado')
                                part=os.read(fd,64*1024)
                                if not part:break
                                if count==0:
                                    require(file_kind(path,part[:16])==kind,'conteúdo SQLite sem prova de cópia')
                                count+=len(part);require(count<=node.st_size,'snapshot mudou')
                                h.update(part);out.write(part)
                        if count==0:require(file_kind(path,b'')==kind,'conteúdo SQLite sem prova de cópia')
                        require((kind!='sqlite-copy' or count>=100) and count==node.st_size and same(node,os.fstat(fd)),'arquivo mudou durante backup')
                    finally:os.close(fd)
                    rows.append({'path':path,'size':count,'sha256':h.hexdigest(),'kind':kind});total+=count
                require(same(node,os.stat(name,dir_fd=parent,follow_symlinks=False)),'snapshot mudou durante backup')
            for name in sorted(scopes):walk(root,name,(name,))
            require({r['path'] for r in rows if r['kind']=='sqlite-copy'}==sqlite_copies,'cópias SQLite não correspondem')
            require(same(top,os.fstat(root)) and guard() is True,'snapshot deixou de ser comprovado')
            rows.sort(key=lambda row:row['path'])
            value=manifest(identity,rows,directories=sorted(dirs));raw=json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':')).encode('ascii')
            require(len(raw)<=MAX_MANIFEST,'manifesto muito grande')
            z.writestr(info_for(NAME),raw)
        return {'files':len(rows),'total_bytes':total}
    finally:os.close(root)
