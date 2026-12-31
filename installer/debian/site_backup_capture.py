"""Capture *already quiescent* source into a private UID-owned temporary tree.

Caller is responsible for authoritative source path, quiescence (including
PHP/Python, SFTP and other writers), capacity, and safe disposal. No live
database bytes are copied directly; only the SQLite backup API is used.
No service, source or persistent backup is changed by this module.
"""
import os,stat
from pathlib import Path
from site_backup_manifest import MAX_FILES,MAX_FILE,MAX_TOTAL,safe_path,file_kind
from site_backup_writer import same
from site_hosting_transaction import require
from site_sqlite import copy_database,connection

DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC
WRITE=os.O_WRONLY|os.O_NOFOLLOW|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC

def trusted_dir(fd,uid,private=False):
    i=os.fstat(fd)
    require(stat.S_ISDIR(i.st_mode) and i.st_uid==uid and not i.st_mode&0o7022
            and (not private or stat.S_IMODE(i.st_mode)==0o700),'diretório de captura inseguro')
    return i

def stable(parent,name,original):
    require(same(os.stat(name,dir_fd=parent,follow_symlinks=False),original),'origem mudou durante captura')

def bounded_names(fd,limit=MAX_FILES):
    result=[]
    with os.scandir(fd) as entries:
        for entry in entries:
            require(len(result)<limit,'diretório extenso')
            result.append(entry.name)
    return sorted(result)

def new_dir(parent,name,uid):
    os.mkdir(name,0o700,dir_fd=parent)
    fd=os.open(name,DIR,dir_fd=parent)
    try:trusted_dir(fd,uid,private=True)
    except BaseException:os.close(fd);raise
    return fd

def capture(source,target,identity,*,guard,max_bytes,derived_venv=None,extended_sqlite=False):
    uid=identity.get('uid') if type(identity) is dict else None
    require(type(uid) is int and uid>0 and os.geteuid()==uid and callable(guard) and guard() is True
            and type(max_bytes) is int and 0<max_bytes<=MAX_TOTAL and type(extended_sqlite) is bool,'captura exige UID e capacidade comprovados')
    runtime=identity.get('runtime')
    require(runtime in ('php','python-wsgi','python-asgi'),'runtime divergente')
    origin=os.open(source,DIR);dest=None
    try:
        top=trusted_dir(origin,uid);dest=os.open(target,DIR);target_top=trusted_dir(dest,uid,private=True)
        # Trusted adapter selects both roots; refuse aliases and overlap.
        src_path=Path(os.readlink('/proc/self/fd/'+str(origin)))
        dst_path=Path(os.readlink('/proc/self/fd/'+str(dest)))
        require(src_path.is_absolute() and dst_path.is_absolute() and src_path!=dst_path
                and src_path not in dst_path.parents and dst_path not in src_path.parents
                and not bounded_names(dest,1),'destino de captura não é privado e vazio')
        # The root caller independently checks every retained folder against
        # its root journal before and after capture. The site UID only omits
        # the exact root-private shape, never a UID-owned substitute.
        import re
        names=bounded_names(origin,67);scopes=set(names)
        for name in names:
            if re.fullmatch(r'\.restore-[a-f0-9]{32}',name):
                info=os.stat(name,dir_fd=origin,follow_symlinks=False)
                require(stat.S_ISDIR(info.st_mode) and info.st_uid==info.st_gid==0
                        and stat.S_IMODE(info.st_mode)==0o700 and info.st_dev==top.st_dev,
                        'original retido inseguro')
                scopes.remove(name)
        if "log" in scopes:
            from site_log_scope import omit_ephemeral_log
            require(omit_ephemeral_log(origin,uid,os.getegid()),"log inseguro")
            scopes.remove("log")
        allowed={'public','data'}|({'app'} if runtime!='php' else set())
        require(scopes<=allowed and ('public' in scopes) and (runtime=='php' or 'app' in scopes),
                'escopos de captura divergentes')
        dirs=0;files=0;total=0;sqlite_copies=set()
        def walk(parent,out,name,parts):
            nonlocal dirs,files,total
            require(guard() is True and len(parts)<=16,'fronteira ou profundidade de captura inválida')
            path='/'.join(parts);i=os.stat(name,dir_fd=parent,follow_symlinks=False)
            require(i.st_dev==top.st_dev and i.st_uid==uid and not i.st_mode&0o7022,
                    'entrada de origem insegura')
            if len(parts)>1:safe_path(path)
            require(not path.startswith('app/.deploy-'),'deploy Python pendente exige revisão')
            if stat.S_ISDIR(i.st_mode):
                if path=='app/.venv':
                    # Venv is regenerated, not archived; only an independently
                    # verified exact derived environment may be omitted.
                    require(callable(derived_venv) and derived_venv(parent,name,i) is True,
                            'ambiente Python derivado não comprovado')
                    stable(parent,name,i)
                    return
                dirs+=1;require(dirs<=MAX_FILES,'diretórios demais')
                fd=os.open(name,DIR,dir_fd=parent);candidate=None
                try:
                    require(same(i,os.fstat(fd)),'diretório de origem mudou')
                    names=bounded_names(fd)
                    # Refuse live SQLite sidecars rather than silently omitting
                    # writes. Support for copying immutable WAL/journal sets
                    # will be a separate verified recovery path.
                    require(not any(x.endswith(('-wal','-shm','-journal')) for x in names),'SQLite auxiliar exige revisão')
                    candidate=new_dir(out,name,uid)
                    for child in names:walk(fd,candidate,child,(*parts,child))
                    require(same(i,os.fstat(fd)),'diretório mudou durante captura')
                    os.fsync(candidate)
                finally:
                    if candidate is not None:os.close(candidate)
                    os.close(fd)
            else:
                files+=1
                require(stat.S_ISREG(i.st_mode) and i.st_nlink==1 and 0<=i.st_size<=MAX_FILE
                        and files<=MAX_FILES and total+i.st_size<=max_bytes,'arquivo inseguro ou limite de captura')
                fd=os.open(name,READ,dir_fd=parent)
                try:
                    require(same(i,os.fstat(fd)),'arquivo de origem mudou')
                    header=os.read(fd,16)
                    kind=file_kind(path,header)
                    if kind=='sqlite-copy':
                        require(name.endswith('.sqlite3') or extended_sqlite,'extensão SQLite exige rollback compatível')
                        require(stat.S_IMODE(i.st_mode)==0o600,'SQLite fora da fronteira privada')
                        # SQLite API opens via already verified parent fd;
                        # absence of sidecars and quiescence are required.
                        src=Path('/proc/self/fd')/str(parent)/name
                        dst=Path('/proc/self/fd')/str(out)/name
                        # Check SQLite logical pages *before* allocating the
                        # candidate, not just its post-copy size. With no WAL
                        # or journal, this cannot exceed the physical source.
                        db=connection(src)
                        try:
                            pages=db.execute('PRAGMA page_count').fetchone()[0]
                            size=db.execute('PRAGMA page_size').fetchone()[0]
                            require(type(pages) is int and type(size) is int and pages>0 and size>0
                                    and pages*size<=min(i.st_size,max_bytes-total,MAX_FILE),
                                    'SQLite excede capacidade admitida')
                        finally:db.close()
                        copy_database(src,dst)
                        copied=os.stat(name,dir_fd=out,follow_symlinks=False)
                        require(stat.S_ISREG(copied.st_mode) and copied.st_uid==uid and copied.st_nlink==1
                                and stat.S_IMODE(copied.st_mode)==0o600 and copied.st_size<=MAX_FILE
                                and total+copied.st_size<=max_bytes,'cópia SQLite divergente')
                        total+=copied.st_size;sqlite_copies.add(path)
                    else:
                        os.lseek(fd,0,os.SEEK_SET);count=0
                        target_fd=os.open(name,WRITE,0o600,dir_fd=out)
                        with os.fdopen(target_fd,'wb') as output:
                            while True:
                                require(guard() is True,'fronteira de captura perdeu prova')
                                chunk=os.read(fd,65536)
                                if not chunk:break
                                count+=len(chunk);require(count<=i.st_size,'arquivo de origem mudou')
                                output.write(chunk)
                            output.flush();os.fsync(output.fileno())
                            copied=os.fstat(output.fileno())
                            require(count==i.st_size and stat.S_ISREG(copied.st_mode) and copied.st_uid==uid
                                    and copied.st_nlink==1 and stat.S_IMODE(copied.st_mode)==0o600
                                    and copied.st_size==count,'arquivo candidato divergente')
                        total+=count
                    require(same(i,os.fstat(fd)),'arquivo mudou durante captura')
                finally:os.close(fd)
            stable(parent,name,i)
        for scope in sorted(scopes):
            require(stat.S_ISDIR(os.stat(scope,dir_fd=origin,follow_symlinks=False).st_mode),'escopo de captura não é diretório')
            walk(origin,dest,scope,(scope,))
        require(same(top,os.fstat(origin)) and guard() is True,'fronteira de captura perdeu prova')
        current=os.fstat(dest)
        require((current.st_dev,current.st_ino)==(target_top.st_dev,target_top.st_ino),'destino de captura mudou')
        os.fsync(dest)
        return {'files':files,'bytes':total,'directories':dirs,'sqlite_copies':sqlite_copies}
    finally:
        if dest is not None:os.close(dest)
        os.close(origin)
