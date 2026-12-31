"""Private generation-bound site backup keys, not a live worker or endpoint.

Root owns persistent key files and passes only a read-only FD to a dedicated
cipher UID. Callers must verify site identity, maintenance locks, exact
authorization and recovery policy before creating keys. No backup or restore,
key rotation, export, deletion or adoption from other locations is performed.
"""
import hashlib,json,os,re,stat
from pathlib import Path
from site_backup_manifest import site_identity
from site_specs import SiteSpec
from site_hosting_transaction import require

ROOT=Path('/var/lib/vps-control-hosting/site-backup-keys')
SHA=re.compile(r'[a-f0-9]{64}\Z')
CIPHER='vps-control-site-backup-cipher'

def generation(identity):
    require(type(identity) is dict and set(identity)=={'slug','domain','site_id','created_at','uid','runtime'},
            'identidade de chave inválida')
    s=SiteSpec(identity['slug'],identity['domain'],local=identity['domain'].endswith('.test'))
    require(site_identity(s,identity['site_id'],identity['created_at'],identity['uid'],runtime=identity['runtime'])==identity,
            'identidade de chave divergente')
    stable={key:identity[key] for key in ('slug','domain','site_id','created_at','uid')}
    return hashlib.sha256(json.dumps(stable,ensure_ascii=True,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()

def cipher_account(identity,*,account=None,group=None,accounts=None,groups=None):
    import pwd,grp
    account=account or pwd.getpwnam(CIPHER)
    group=group or grp.getgrgid(account.pw_gid)
    accounts=pwd.getpwall() if accounts is None else accounts
    groups=grp.getgrall() if groups is None else groups
    require(account.pw_name==CIPHER and account.pw_uid>0 and account.pw_uid!=identity['uid'] and account.pw_gid>0
            and account.pw_shell in ('/usr/sbin/nologin','/bin/false')
            and group.gr_gid==account.pw_gid and group.gr_name==CIPHER and set(group.gr_mem)<={CIPHER}
            and all(a.pw_uid!=account.pw_uid or a.pw_name==CIPHER for a in accounts)
            and all(a.pw_gid!=account.pw_gid or a.pw_name==CIPHER for a in accounts)
            and all(g.gr_gid==account.pw_gid or CIPHER not in g.gr_mem for g in groups),
            'UID de cifra não exclusivo')
    return account.pw_uid,account.pw_gid

def stable(i):return (i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_size,i.st_mtime_ns,i.st_ctime_ns,i.st_nlink)

class Keyring:
    """Alternate path and owner used only for isolated fixtures."""
    def __init__(self,root,owner):
        self.root=Path(root);self.owner=owner
        require(self.root.is_absolute() and self.root.resolve()==self.root and type(owner) is int and owner>=0,
                'diretório de chaves inválido')

    def folder(self):
        fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            i=os.fstat(fd)
            require(stat.S_ISDIR(i.st_mode) and i.st_uid==self.owner and stat.S_IMODE(i.st_mode)==0o700
                    and (i.st_dev,i.st_ino)==(self.root.lstat().st_dev,self.root.lstat().st_ino),
                    'diretório de chaves inseguro')
        except BaseException:os.close(fd);raise
        return fd

    def _key(self,folder,name):
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=folder)
        try:
            i=os.fstat(fd)
            require(stat.S_ISREG(i.st_mode) and i.st_uid==self.owner and stat.S_IMODE(i.st_mode)==0o600
                    and i.st_nlink==1 and i.st_size==32,'chave não comprovada')
            data=bytearray(33)
            try:
                with os.fdopen(os.dup(fd),'rb',buffering=0) as handle:
                    n=handle.readinto(data)
                    require(n==32 and handle.read(1)==b'','chave inválida')
                require(stable(i)==stable(os.fstat(fd)) and stable(i)==stable(os.stat(name,dir_fd=folder,follow_symlinks=False)),
                        'chave mudou')
                os.lseek(fd,0,os.SEEK_SET)
                keyid=hashlib.sha256(memoryview(data)[:32]).hexdigest()
            finally:
                data[:]=b'\x00'*len(data)
            return fd,keyid
        except BaseException:os.close(fd);raise

    def inspect(self,identity):
        fd=self.folder()
        try:
            descriptor,keyid=self._key(fd,generation(identity)+'.key');os.close(descriptor)
            return keyid
        finally:os.close(fd)

    def create(self,identity,*,confirmed=False):
        require(confirmed is True,'criação da chave exige confirmação')
        name=generation(identity)+'.key';folder=self.folder()
        try:
            fd=os.open(name,os.O_WRONLY|os.O_NOFOLLOW|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC,0o600,dir_fd=folder)
            # No automatic unlink: partial creation or interrupted sync needs
            # separate review. Never overwrite an existing recovery key.
            data=bytearray()
            try:
                data.extend(os.getrandom(32))
                require(len(data)==32 and os.write(fd,data)==32,'criação de chave interrompida')
                os.fchmod(fd,0o600);os.fsync(fd)
            finally:
                data[:]=b'\x00'*len(data);os.close(fd)
            os.fsync(folder)
            descriptor,keyid=self._key(folder,name);os.close(descriptor)
            return keyid
        finally:os.close(folder)

    def open_verified(self,identity,expected_keyid):
        require(type(expected_keyid) is str and SHA.fullmatch(expected_keyid),'identidade de chave inválida')
        folder=self.folder()
        try:
            fd,keyid=self._key(folder,generation(identity)+'.key')
            if keyid!=expected_keyid:
                os.close(fd);require(False,'chave diverge do plano')
            return fd # caller must close; FD_CLOEXEC until explicit child handoff
        finally:os.close(folder)

def system_keyring(identity):
    require(os.geteuid()==0,'chaves de backup exigem root')
    cipher_account(identity)
    # Directory provisioning is separate and root-authorized; no implicit
    # creation of account, directory or key when merely inspecting a site.
    require(ROOT.parent.resolve()==ROOT.parent,'raiz de chaves insegura')
    for parent in ROOT.parents:
        i=parent.lstat()
        require(stat.S_ISDIR(i.st_mode) and i.st_uid==0 and not stat.S_IMODE(i.st_mode)&0o022,
                'pai de chaves inseguro')
    return Keyring(ROOT,0)
