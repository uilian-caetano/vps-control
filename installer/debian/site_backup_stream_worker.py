"""Fixed site-UID capture + ZIP stream producer for reserved-site backup.

Root holds shared maintenance locks, verifies reserved-site boundary and exact
single child PID/starttime, admits bounded tmpfs capacity, opens private gate
and receipt descriptors. Root may close gate to abort. This worker reads no
credentials, cannot encrypt/decrypt or publish a backup, and cannot accept an
arbitrary source or destination from an API. No live invocation in this build.
"""
import fcntl,json,os,pwd,re,stat,sys
from pathlib import Path
# Executed with -I -B; only the trusted installed sibling modules are resolved.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_specs import SiteSpec
from site_backup_manifest import site_identity,MAX_TOTAL
from site_backup_capture import capture
from site_backup_writer import write_snapshot
from site_hosting_transaction import require

ROOT=Path('/run/vps-control-site-backup')
JOB=re.compile(r'[a-f0-9]{32}\Z')

def gate(fd):
    require(type(fd) is int and fd>=3,'descritor de prova inválido')
    flags=fcntl.fcntl(fd,fcntl.F_GETFL)
    require(flags&os.O_ACCMODE==os.O_RDONLY and stat.S_ISFIFO(os.fstat(fd).st_mode),'canal de prova inválido')
    # Blocking initial handshake, bounded by the parent process deadline.
    require(os.read(fd,1)==b'1','prova de processo não recebida')
    fcntl.fcntl(fd,fcntl.F_SETFL,flags|os.O_NONBLOCK)
    def active():
        try:os.read(fd,1)
        except BlockingIOError:return True
        return False # EOF/cancellation or unexpected extra input
    return active

def validate(identity,job,max_bytes):
    require(type(identity) is dict and set(identity)=={'slug','domain','site_id','created_at','uid','runtime'}
            and type(job) is str and JOB.fullmatch(job) and type(max_bytes) is int and 0<max_bytes<=MAX_TOTAL,
            'pedido de captura inválido')
    target=SiteSpec(identity['slug'],identity['domain'],local=identity['domain'].endswith('.test'))
    require(site_identity(target,identity['site_id'],identity['created_at'],identity['uid'],runtime=identity['runtime'])==identity,
            'identidade de captura divergente')
    return target

def produce(source,target,output,identity,*,guard,max_bytes,extended_sqlite=False):
    require(type(max_bytes) is int and 0<max_bytes<=MAX_TOTAL and guard() is True and type(extended_sqlite) is bool,
            'capacidade ou prova de captura ausente')
    copied=capture(source,target,identity,guard=guard,max_bytes=max_bytes,extended_sqlite=extended_sqlite)
    proof=write_snapshot(target,output,identity,guard=guard,sqlite_copies=copied['sqlite_copies'],extended_sqlite=extended_sqlite)
    require(guard() is True and proof['files']==copied['files'] and proof['total_bytes']==copied['bytes'],
            'arquivo de captura divergente')
    return proof

def worker(identity,job,max_bytes,*,gate_fd=3,receipt_fd=4,extended_sqlite=False):
    target=validate(identity,job,max_bytes)
    user=pwd.getpwnam(target.user)
    require(os.geteuid()==user.pw_uid==identity['uid'] and user.pw_uid>0 and os.getegid()==user.pw_gid
            and set(os.getgroups())<={user.pw_gid},'UID de captura divergente')
    require(stat.S_ISFIFO(os.fstat(receipt_fd).st_mode) and fcntl.fcntl(receipt_fd,fcntl.F_GETFL)&os.O_ACCMODE==os.O_WRONLY,
            'recibo de captura inválido')
    stage=ROOT/job/'snapshot'
    parent=stage.parent.lstat()
    require(stage.parent.resolve()==stage.parent and stat.S_ISDIR(parent.st_mode) and parent.st_uid==0
            and stat.S_IMODE(parent.st_mode)==0o711,'diretório de trabalho não comprovado')
    # Positive readiness on the private receipt channel distinguishes a
    # cancelled gate from an import or startup failure.
    require(os.write(receipt_fd,b"ready\n")==6,'recibo inicial interrompido')
    guard=gate(gate_fd)
    proof=produce(Path(target.root).parent,stage,sys.stdout.buffer,identity,guard=guard,max_bytes=max_bytes,extended_sqlite=extended_sqlite)
    sys.stdout.buffer.flush()
    raw=(json.dumps(proof,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
    require(len(raw)<=128 and os.write(receipt_fd,raw)==len(raw),'recibo de captura interrompido')

def main():
    try:
        require((len(sys.argv)==4 or (len(sys.argv)==5 and sys.argv[4]=='--extended-sqlite'))
                and len(sys.argv[1])<=1024 and sys.argv[3].isascii() and sys.argv[3].isdigit(),
                'pedido de captura inválido')
        worker(json.loads(sys.argv[1]),sys.argv[2],int(sys.argv[3]),extended_sqlite=len(sys.argv)==5)
        return 0
    except BaseException:
        # No source contents, path or exception body in stdout/stderr.
        sys.stderr.write('Captura de backup recusada.\n')
        return 1

if __name__=='__main__':sys.exit(main())
