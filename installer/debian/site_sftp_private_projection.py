"""immutable generation of site-scoped download files.

No broad binds. Supervisor stage contains only bytes delivered from a site-UID
bounded child stream; fixed chroot is independently verified under native locks.
This module never creates site authorization, no refresh or removal of unknown
files. Caller journals promotion and revocation, verifies identity/receipt.
"""
import hashlib,json,os,re,stat
from pathlib import Path
from site_sftp_private_frames import names
from site_sftp_private_scope import MAX_TOTAL
from site_hosting_transaction import require
DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
def control_gid():return 0 if os.geteuid()==0 else os.getegid()
HEX=re.compile(r'[a-f0-9]{64}\Z')

def identity(site,uid,gid):
    require(type(site) is str and re.fullmatch(r'[a-z][a-z0-9-]{1,18}[a-z0-9]',site)
            and type(uid) is int and uid>0 and type(gid) is int and gid>0,"identidade inválida")
    return {'site':site,'uid':uid,'gid':gid}

def manifest(site,uid,gid,dbs,logs,receipt):
    ident=identity(site,uid,gid);want=names(dbs,logs)
    require(type(receipt) is dict and set(receipt)=={'entries','bytes'} and type(receipt['entries']) is list
            and len(receipt['entries'])==len(want) and type(receipt['bytes']) is int and 0<=receipt['bytes']<=MAX_TOTAL,"recibo inválido")
    total=0
    for expected,entry in zip(want,receipt['entries']):
        require(type(entry) is dict and set(entry)=={'path','size','sha256'}
                and entry['path']==expected and type(entry['size']) is int and 0<=entry['size']<=MAX_TOTAL-total
                and type(entry['sha256']) is str and HEX.fullmatch(entry['sha256']),"entrada divergente")
        total+=entry['size']
    require(total==receipt['bytes'],"total inválido")
    return {'version':1,**ident,'databases':sorted(dbs),'logs':sorted(logs),'receipt':receipt}

def open_dir(path,owner,gid,mode):
    fd=os.open(path,DIR)
    try:
        info=os.fstat(fd)
        require(info.st_uid==owner and info.st_gid==gid and stat.S_IMODE(info.st_mode)==mode,"diretório inseguro")
        return fd
    except BaseException:os.close(fd);raise

def check_file(fd,owner,gid,mode,entry):
    i=os.fstat(fd)
    require(stat.S_ISREG(i.st_mode) and i.st_uid==owner and i.st_gid==gid and stat.S_IMODE(i.st_mode)==mode
            and i.st_nlink==1 and i.st_size==entry['size'],"arquivo de exporte inseguro")
    digest=hashlib.sha256()
    while True:
        data=os.read(fd,65536)
        if not data:break
        digest.update(data)
    require(digest.hexdigest()==entry['sha256'],"digest divergente")
    return True

def canonical(m):
    require(type(m) is dict and set(m)=={'version','site','uid','gid','databases','logs','receipt'}
            and type(m['version']) is int and m['version']==1
            and m==manifest(m['site'],m['uid'],m['gid'],m['databases'],m['logs'],m['receipt']),"manifesto inválido")
    return m

def verify_tree(path,m,*,sealed,owner=None):
    m=canonical(m);owner=os.geteuid() if owner is None else owner;gid=m['gid'] if sealed else os.getegid()
    mode=0o750 if sealed else 0o700
    root=open_dir(path,owner,gid,mode);dirs={}
    try:
        expected={'data','logs'}|({'.manifest.json'} if sealed else set())
        require(set(os.listdir(root))==expected,"árvore de exporte divergente")
        for name in ('data','logs'):
            fd=os.open(name,DIR,dir_fd=root);dirs[name]=fd;i=os.fstat(fd)
            require(i.st_uid==owner and i.st_gid==gid and stat.S_IMODE(i.st_mode)==mode,"subdiretório inseguro")
            want={x['path'].split('/')[1] for x in m['receipt']['entries'] if x['path'].split('/')[0]==name}
            require(set(os.listdir(fd))==want,"conteúdo de exporte divergente")
        for entry in m['receipt']['entries']:
            folder,name=entry['path'].split('/')
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=dirs[folder])
            try:check_file(fd,owner,gid,0o440 if sealed else 0o600,entry)
            finally:os.close(fd)
        if sealed:
            fd=os.open('.manifest.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=root)
            try:
                payload=(json.dumps(m,sort_keys=True,separators=(',',':'))+'\n').encode()
                i=os.fstat(fd)
                require(stat.S_ISREG(i.st_mode) and i.st_uid==owner and i.st_gid==control_gid()
                        and stat.S_IMODE(i.st_mode)==0o600 and i.st_nlink==1 and i.st_size==len(payload)
                        and os.read(fd,len(payload)+1)==payload,"manifesto local divergente")
            finally:os.close(fd)
        return True
    finally:
        for fd in dirs.values():os.close(fd)
        os.close(root)

def seal(stage,m,*,guard):
    m=canonical(m);require(callable(guard) and guard() is True and verify_tree(stage,m,sealed=False),"fronteira inválida")
    root=open_dir(stage,os.geteuid(),os.getegid(),0o700);dirs={}
    try:
        for folder in ('data','logs'):dirs[folder]=os.open(folder,DIR,dir_fd=root)
        for entry in m['receipt']['entries']:
            require(guard() is True,"fronteira perdida")
            folder,name=entry['path'].split('/')
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=dirs[folder])
            try:
                check_file(fd,os.geteuid(),os.getegid(),0o600,entry)
                os.fchown(fd,os.geteuid(),m['gid']);os.fchmod(fd,0o440);os.fsync(fd)
            finally:os.close(fd)
        payload=(json.dumps(m,sort_keys=True,separators=(',',':'))+'\n').encode()
        fd=os.open('.manifest.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root)
        with os.fdopen(fd,'wb') as out:
            os.fchown(out.fileno(),os.geteuid(),control_gid());out.write(payload);out.flush();os.fsync(out.fileno())
        for fd in dirs.values():os.fchown(fd,os.geteuid(),m['gid']);os.fchmod(fd,0o750);os.fsync(fd)
        os.fchown(root,os.geteuid(),m['gid']);os.fchmod(root,0o750);os.fsync(root)
    finally:
        for fd in dirs.values():os.close(fd)
        os.close(root)
    require(guard() is True and verify_tree(stage,m,sealed=True),"projeção não selada")
    return True

def read_sealed(path,*,site,uid,gid):
    root=open_dir(path,os.geteuid(),gid,0o750)
    try:
        fd=os.open('.manifest.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=root)
        try:
            i=os.fstat(fd)
            require(stat.S_ISREG(i.st_mode) and i.st_uid==os.geteuid() and i.st_gid==control_gid()
                    and stat.S_IMODE(i.st_mode)==0o600 and i.st_nlink==1 and 0<i.st_size<=16384,"manifesto inseguro")
            payload=os.read(fd,i.st_size+1)
            require(len(payload)==i.st_size,"manifesto truncado")
        finally:os.close(fd)
    finally:os.close(root)
    m=canonical(json.loads(payload))
    require({k:m[k] for k in ('site','uid','gid')}==identity(site,uid,gid)
            and payload==(json.dumps(m,sort_keys=True,separators=(',',':'))+'\n').encode()
            and verify_tree(path,m,sealed=True),"projeção de outra identidade ou alterada")
    return m

def check_parent(path,mode):
    p=Path(path);require(p.is_absolute() and p.resolve()==p,"raiz de projeção divergente")
    fd=open_dir(p,os.geteuid(),control_gid(),mode)
    try:return os.fstat(fd)
    finally:os.close(fd)

def sync(path):
    fd=os.open(path,DIR)
    try:os.fsync(fd)
    finally:os.close(fd)

def remove_sealed(path,m,*,guard):
    # Only a verified exact generated tree, never recursive removal.
    p=Path(path);require(guard() is True and verify_tree(p,m,sealed=True),"projeção não comprovada")
    root=os.open(p,DIR);dirs={}
    try:
        for folder in ('data','logs'):dirs[folder]=os.open(folder,DIR,dir_fd=root)
        for entry in m['receipt']['entries']:
            require(guard() is True,"fronteira perdida")
            folder,name=entry['path'].split('/')
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=dirs[folder])
            try:
                check_file(fd,os.geteuid(),m['gid'],0o440,entry)
                actual=os.stat(name,dir_fd=dirs[folder],follow_symlinks=False)
                opened=os.fstat(fd)
                require((actual.st_dev,actual.st_ino)==(opened.st_dev,opened.st_ino),"entrada substituída")
                os.unlink(name,dir_fd=dirs[folder])
            finally:os.close(fd)
        for folder in ('data','logs'):
            require(not os.listdir(dirs[folder]),"diretório não vazio")
            os.rmdir(folder,dir_fd=root)
        os.unlink('.manifest.json',dir_fd=root);os.fsync(root)
        require(not os.listdir(root),"projeção não vazia")
    finally:
        for fd in dirs.values():os.close(fd)
        os.close(root)
    p.rmdir();sync(p.parent)
    return True

def publish_initial(stage,chroot,m,*,guard):
    """Publish one sealed exact generation; refuse overwrite/unknown state."""
    stage,chroot=Path(stage),Path(chroot)
    m=canonical(m);require(guard() is True,"fronteira perdida")
    private_parent=check_parent(stage.parent,0o700)
    home=check_parent(chroot,0o755)
    require(stage.resolve()==stage and private_parent.st_dev==home.st_dev and
            stage.parent!=chroot and not os.path.lexists(chroot/'private')
            and set(os.listdir(chroot))=={'public'} and verify_tree(stage,m,sealed=True),"alvo/stage divergente")
    require(guard() is True,"fronteira perdida")
    os.rename(stage,chroot/'private')
    sync(stage.parent);sync(chroot)
    require(guard() is True and verify_tree(chroot/'private',m,sealed=True),"publicação não comprovada")
    return True

def withdraw(chroot,staging,*,site,uid,gid,guard):
    """Fence a known generation by moving to root-private staging first.

    The caller owns the native locks and guarantees no active SFTP sessions,
    journals the move, and may subsequently remove only the exact sealed tree.
    """
    chroot,staging=Path(chroot),Path(staging)
    require(guard() is True,"fronteira perdida")
    home=check_parent(chroot,0o755);base=check_parent(staging.parent,0o700)
    require(home.st_dev==base.st_dev and not os.path.lexists(staging) and set(os.listdir(chroot))=={'public','private'},"alvo divergente")
    m=read_sealed(chroot/'private',site=site,uid=uid,gid=gid)
    require(guard() is True,"fronteira perdida")
    os.rename(chroot/'private',staging)
    sync(chroot);sync(staging.parent)
    require(guard() is True and set(os.listdir(chroot))=={'public'}
            and verify_tree(staging,m,sealed=True),"retiro da projeção não comprovado")
    return m
