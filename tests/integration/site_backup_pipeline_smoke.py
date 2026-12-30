"""Disposable non-root fixture: Python ZIP -> PHP authenticated pipe -> sealed
memfd -> Python UID staging. No real site, systemd, key, or host files."""
import fcntl,hashlib,json,os,sqlite3,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_writer import write_snapshot
from site_backup_restore_stage import stage
from site_backup_manifest import site_identity
from site_specs import SiteSpec
from site_backup_capture import capture
from site_hosting_transaction import require

PHP='/usr/bin/php8.4'
CLI=Path(__file__).resolve().parents[2]/'src/bin/site-backup-cipher.php'
SEALS=fcntl.F_SEAL_SEAL|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_GROW|fcntl.F_SEAL_WRITE
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}
def sealed_key():
    fd=os.memfd_create('synthetic-backup-key',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
    os.write(fd,os.urandom(32));os.lseek(fd,0,os.SEEK_SET)
    fcntl.fcntl(fd,fcntl.F_ADD_SEALS,SEALS)
    return fd
def invoke(key,op,context,**kwargs):
    # Test process is isolated and single-threaded. FD 3 is reserved only
    # during spawn; key bytes never appear in argv, environment or on disk.
    copies=[]
    try:
        # A caller stream (e.g. encrypted archive output) may itself occupy
        # FD3. Preserve it on a different descriptor before reserving FD3.
        for field in ('stdin','stdout','stderr'):
            item=kwargs.get(field)
            fd=item if type(item) is int else item.fileno() if hasattr(item,'fileno') else None
            if fd==3:
                duplicate=fcntl.fcntl(fd,fcntl.F_DUPFD_CLOEXEC,20)
                copies.append(duplicate);kwargs[field]=duplicate
        try:old=os.dup(3)
        except OSError:old=None
        try:
            os.dup2(key,3,inheritable=False)
            os.lseek(3,0,os.SEEK_SET)
            return subprocess.Popen([PHP,str(CLI),op,context],pass_fds=(3,),env=ENV,**kwargs)
        finally:
            if old is None:os.close(3)
            else:
                os.dup2(old,3,inheritable=False);os.close(old)
    finally:
        for duplicate in copies:os.close(duplicate)
def smoke():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VPS_CONTROL_CI_DISPOSABLE')=='1'
            and os.geteuid()>0,'isolated nonroot CI fixture required')
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);source=base/'source';source.mkdir(mode=0o700)
        snapshot=base/'snapshot';snapshot.mkdir(mode=0o700)
        (source/'public').mkdir(mode=0o700);(source/'data').mkdir(mode=0o700)
        (source/'public/index.php').write_text('synthetic PHP fixture')
        (source/'public/empty').mkdir(mode=0o700)
        live=source/'data/fixture.sqlite3'
        with sqlite3.connect(live) as db:
            db.execute('CREATE TABLE fixture(x INTEGER)');db.execute('INSERT INTO fixture VALUES(42)')
        live.chmod(0o600);original=live.read_bytes()
        identity=site_identity(SiteSpec('demo','demo.test',local=True),1,100,os.geteuid(),runtime='php')
        context=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()
        captured=capture(source,snapshot,identity,guard=lambda:True,max_bytes=1024*1024)
        require(captured['sqlite_copies']=={'data/fixture.sqlite3'} and live.read_bytes()==original,'source changed')
        # Move key beyond FD3 before spawn, which reserves FD3 transiently.
        raw_key=sealed_key();key=fcntl.fcntl(raw_key,fcntl.F_DUPFD_CLOEXEC,10);os.close(raw_key)
        try:
            archive=base/'synthetic.enc'
            with archive.open('xb') as encrypted:
                proc=invoke(key,'encrypt',context,stdin=subprocess.PIPE,stdout=encrypted,stderr=subprocess.PIPE)
                try:
                    proof=write_snapshot(snapshot,proc.stdin,identity,guard=lambda:True,sqlite_copies=captured['sqlite_copies'])
                    proc.stdin.close();proc.stdin=None
                    unused,err=proc.communicate(timeout=15)
                    require(proc.returncode==0 and not err,'cipher pipeline failed')
                finally:
                    if proc.poll() is None:proc.kill();proc.wait(timeout=5)
            # Cipher verification emits zero plaintext.
            with archive.open('rb') as encrypted:
                proc=invoke(key,'verify',context,stdin=encrypted,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                out,err=proc.communicate(timeout=15)
                require(proc.returncode==0 and out==err==b'','cipher verify failed')
            # Decode only to bounded CI fixture memfd; production must admit
            # memory/disk separately and cannot allocate an arbitrary size.
            fd=os.memfd_create('synthetic-decoded-zip',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
            with os.fdopen(fd,'w+b') as decoded,archive.open('rb') as encrypted:
                proc=invoke(key,'decode-stage',context,stdin=encrypted,stdout=decoded,stderr=subprocess.PIPE)
                out,err=proc.communicate(timeout=15)
                require(proc.returncode==0 and not err and os.fstat(fd).st_size<1024*1024,'cipher decode failed')
                fcntl.fcntl(fd,fcntl.F_ADD_SEALS,SEALS)
                require(fcntl.fcntl(fd,fcntl.F_GET_SEALS)==SEALS,'decoded ZIP not immutable')
                decoded.seek(0)
                target=base/'candidate';target.mkdir(mode=0o700)
                require(stage(decoded,target,identity,guard=lambda:True)==proof,'candidate mismatches archive')
                require((target/'public/index.php').read_text()=='synthetic PHP fixture','fixture file mismatch')
                require((target/'public/empty').is_dir(),'empty directory lost')
                with sqlite3.connect(target/'data/fixture.sqlite3') as db:
                    require(db.execute('SELECT x FROM fixture').fetchone()==(42,),'SQLite fixture lost')
            tampered=archive.read_bytes()[:-1]
            proc=invoke(key,'verify',context,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            out,err=proc.communicate(tampered,timeout=15)
            require(proc.returncode!=0 and out==b'','truncated ciphertext accepted')
        finally:os.close(key)
    print('OK real disposable UID capture/SQLite API/empty directories/archive/encryption pipe/verify/sealed staging; no live paths.',flush=True)
if __name__=='__main__':smoke()
