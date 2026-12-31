"""Private staging of a verified, authenticated site archive under site UID.

No live path is changed. Caller must authenticate ciphertext completely before
calling, hold the site boundary, and supply a private immutable seekable
stream plus an already empty, independently identified staging directory.
This is not restoration: no activation or mode/owner promotion, and no MariaDB or service changes.
"""
import hashlib,json,os,stat,zipfile
from pathlib import Path
from site_backup_manifest import NAME,MAX_MANIFEST,manifest,unique,verify_archive,bounded_zip
from site_hosting_transaction import require

DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC

def owned_dir(fd,uid):
    s=os.fstat(fd)
    require(stat.S_ISDIR(s.st_mode) and s.st_uid==uid and stat.S_IMODE(s.st_mode)==0o700,
            'diretório candidato inseguro')
    return s

def descend(parent,name,uid):
    try:
        os.mkdir(name,0o700,dir_fd=parent)
        os.fsync(parent)
    except FileExistsError:pass
    child=os.open(name,DIR,dir_fd=parent)
    try:owned_dir(child,uid)
    except BaseException:
        os.close(child);raise
    return child

def stage(source,target,identity,*,guard,expected_inode=None,max_bytes=None):
    uid=identity.get('uid') if type(identity) is dict else None
    require(type(uid) is int and uid>0 and os.geteuid()==uid and callable(guard) and guard() is True,
            'restauração exige fronteira UID comprovada')
    # The complete verified stream must be immutable to unrelated tenants.
    # No writing to candidate before the full manifest proof.
    summary=verify_archive(source,identity)
    require(guard() is True and (max_bytes is None or type(max_bytes) is int and 0<=summary["total_bytes"]<=max_bytes),'fronteira ou capacidade de restauração perdeu prova')
    root=os.open(target,DIR)
    try:
        info=owned_dir(root,uid)
        require(expected_inode is None or (info.st_dev,info.st_ino)==expected_inode,'candidato de restauração mudou')
        require(os.listdir(root)==[],'candidato de restauração não vazio')
        bounded_zip(source)
        with zipfile.ZipFile(source,'r') as archive:
            with archive.open(NAME,'r') as inp:raw=inp.read(MAX_MANIFEST+1)
            require(len(raw)<=MAX_MANIFEST,'manifesto extenso')
            record=json.loads(raw,object_pairs_hook=unique)
            require(record==manifest(identity,record['files'],directories=record.get('directories')),'manifesto divergente')
            for path in record.get('directories',[]):
                require(guard() is True,'fronteira de restauração perdeu prova')
                parent=root;fds=[]
                try:
                    for part in path.split('/'):
                        parent=descend(parent,part,uid);fds.append(parent)
                    os.fsync(parent)
                finally:
                    for child in reversed(fds):os.close(child)
            for row in record['files']:
                require(guard() is True,'fronteira de restauração perdeu prova')
                parts=row['path'].split('/')
                parent=root;fds=[]
                try:
                    for part in parts[:-1]:
                        parent=descend(parent,part,uid);fds.append(parent)
                    path=parts[-1]
                    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=parent)
                    count=0;h=hashlib.sha256()
                    with os.fdopen(fd,'wb') as out,archive.open(row['path'],'r') as inp:
                        while True:
                            require(guard() is True,'fronteira de restauração perdeu prova')
                            chunk=inp.read(65536)
                            if not chunk:break
                            count+=len(chunk)
                            require(count<=row['size'],'arquivo candidato excedeu limite')
                            out.write(chunk);h.update(chunk)
                        out.flush();os.fsync(out.fileno())
                        s=os.fstat(out.fileno())
                        require(count==row['size'] and h.hexdigest()==row['sha256']
                                and stat.S_ISREG(s.st_mode) and s.st_uid==uid and s.st_nlink==1
                                and stat.S_IMODE(s.st_mode)==0o600 and s.st_size==count,
                                'arquivo candidato divergente')
                    if row['kind']=='sqlite-copy':
                        # Candidate is private and not active; SQLite path
                        # resolves through already opened parent descriptor.
                        from site_sqlite import connection
                        db=connection(Path('/proc/self/fd')/str(parent)/path)
                        try:require(db.execute('PRAGMA quick_check').fetchall()==[('ok',)],
                                    'cópia SQLite de restauração inválida')
                        finally:db.close()
                    os.fsync(parent)
                finally:
                    for child in reversed(fds):os.close(child)
        require(guard() is True,'fronteira de restauração perdeu prova')
        require(expected_inode is None or (os.fstat(root).st_dev,os.fstat(root).st_ino)==expected_inode,'candidato mudou')
        os.fsync(root)
        return summary
    finally:os.close(root)
