"""Nonroot stage only from an authenticated, sealed ZIP descriptor.
No key access, live site path writes, runtime or publication.
"""
import fcntl,hashlib,json,os,pwd,re,stat,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_backup_stream_worker import ROOT,validate,gate
from site_backup_verify_worker import seals
from site_backup_manifest import NAME,MAX_MANIFEST,MAX_ARCHIVE,verify_archive
from site_backup_restore_stage import stage
from site_hosting_transaction import require

SHA=re.compile(r'[a-f0-9]{64}\Z')
def worker(identity,job,max_bytes,expected,dev,ino,*,source_fd=3,gate_fd=4):
    target=validate(identity,job,max_bytes);user=pwd.getpwnam(target.user)
    require(os.geteuid()==user.pw_uid==identity['uid'] and os.getegid()==user.pw_gid
            and set(os.getgroups())<={user.pw_gid},'UID de restauração divergente')
    require(type(expected) is str and SHA.fullmatch(expected) and type(dev) is int and dev>0
            and type(ino) is int and ino>0,'recibo de restauração inválido')
    i=os.fstat(source_fd)
    require(stat.S_ISREG(i.st_mode) and 0<i.st_size<=MAX_ARCHIVE and fcntl.fcntl(source_fd,fcntl.F_GET_SEALS)==seals(),
            'arquivo de restauração não selado')
    candidate=ROOT/job/'snapshot';parent=candidate.parent.lstat();current=candidate.lstat()
    require(candidate.resolve()==candidate and stat.S_ISDIR(parent.st_mode) and parent.st_uid==0
            and stat.S_IMODE(parent.st_mode)==0o711 and stat.S_ISDIR(current.st_mode) and current.st_uid==user.pw_uid
            and stat.S_IMODE(current.st_mode)==0o700 and (current.st_dev,current.st_ino)==(dev,ino),
            'diretório candidato não comprovado')
    require(os.write(1,b'ready\n')==6,'recibo inicial interrompido')
    guard=gate(gate_fd)
    with os.fdopen(source_fd,'rb',closefd=False) as source:
        proof=verify_archive(source,identity)
        with zipfile.ZipFile(source) as archive,archive.open(NAME) as manifest:
            raw=manifest.read(MAX_MANIFEST+1)
        require(len(raw)<=MAX_MANIFEST and hashlib.sha256(raw).hexdigest()==expected and proof['total_bytes']<=max_bytes,
                'manifesto de restauração divergente')
        require(guard() is True,'fronteira de restauração perdida')
        result=stage(source,candidate,identity,guard=guard,expected_inode=(dev,ino),max_bytes=max_bytes)
    require(result==proof and guard() is True,'recibo de restauração divergente')
    raw=(json.dumps({**proof,'manifest_sha256':expected},sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
    require(len(raw)<=256 and os.write(1,raw)==len(raw),'recibo de restauração interrompido')
def main():
    try:
        require(len(sys.argv)==7 and len(sys.argv[1])<=1024 and all(x.isascii() and x.isdigit() for x in (sys.argv[3],sys.argv[5],sys.argv[6])),'pedido inválido')
        worker(json.loads(sys.argv[1]),sys.argv[2],int(sys.argv[3]),sys.argv[4],int(sys.argv[5]),int(sys.argv[6]))
        return 0
    except BaseException:
        sys.stderr.write('Restauração candidata recusada.\n');return 1
if __name__=='__main__':sys.exit(main())
