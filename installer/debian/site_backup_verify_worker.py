"""Fixed nonroot manifest proof for a sealed authenticated backup ZIP FD."""
import fcntl,hashlib,json,os,pwd,stat,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_backup_manifest import verify_archive,MAX_MANIFEST,NAME,MAX_ARCHIVE
from site_backup_stream_worker import validate
from site_hosting_transaction import require
def seals():
    require(all(hasattr(fcntl,x) for x in ('F_SEAL_SEAL','F_SEAL_GROW','F_SEAL_SHRINK','F_SEAL_WRITE','F_GET_SEALS')),'selos indisponíveis')
    return fcntl.F_SEAL_SEAL|fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_WRITE
def verify(identity,fd=3):
    target=validate(identity,'a'*32,1);user=pwd.getpwnam(target.user)
    require(os.geteuid()==identity['uid']==user.pw_uid and os.getegid()==user.pw_gid
            and set(os.getgroups())<={user.pw_gid},'verificador UID divergente')
    i=os.fstat(fd)
    require(stat.S_ISREG(i.st_mode) and 0<i.st_size<=MAX_ARCHIVE
            and fcntl.fcntl(fd,fcntl.F_GET_SEALS)==seals(),'descritor de arquivo não selado')
    with os.fdopen(fd,'rb',closefd=False) as source:
        source.seek(0);proof=verify_archive(source,identity)
        with zipfile.ZipFile(source) as archive,archive.open(NAME) as manifest:
            raw=manifest.read(MAX_MANIFEST+1);require(len(raw)<=MAX_MANIFEST,'manifesto extenso')
        return {**proof,'manifest_sha256':hashlib.sha256(raw).hexdigest()}
def main():
    try:
        require(len(sys.argv)==2 and len(sys.argv[1])<=1024,'pedido inválido')
        value=verify(json.loads(sys.argv[1]))
        raw=(json.dumps(value,separators=(',',':'))+'\n').encode('ascii')
        require(len(raw)<=256 and os.write(1,raw)==len(raw),'recibo inválido')
        return 0
    except BaseException:
        sys.stderr.write('Verificação de backup recusada.\n');return 1
if __name__=='__main__':sys.exit(main())
