"""Root orchestration of staging only; no live restore, write or publication.
Caller holds exact maintenance locks, reserved site boundary, admitted
protected tmpfs/memory and immutable backup journal proof. Ciphertext is
only archive content root may read. Decrypt under dedicated cipher UID,
seal plaintext memfd, extract under exact site UID after process gate.
"""
import fcntl,hashlib,json,os,re,stat,subprocess,time
from pathlib import Path
from site_backup_child import APP,PHP,PYTHON,spawn,terminate,trusted_entry
from site_backup_pipeline import seals,limits,poll_child,wait_ready,receipt
from site_backup_keyring import cipher_account
from site_backup_quiescence import process_start,require_only_uid_process
from site_backup_stream_worker import ROOT,validate
from site_hosting_transaction import require

HASH=re.compile(r'[a-f0-9]{64}\Z')
def encrypted_proof(fd,expected,cipher_limit,*,deadline=None):
    require(type(expected) is str and HASH.fullmatch(expected),'digest cifrado inválido')
    i=os.fstat(fd)
    require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and stat.S_IMODE(i.st_mode)==0o600
            and i.st_nlink==1 and 0<i.st_size<=cipher_limit
            and fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE==os.O_RDONLY,'arquivo cifrado inseguro')
    os.lseek(fd,0,os.SEEK_SET);h=hashlib.sha256();count=0
    while True:
        require(deadline is None or time.monotonic()<deadline,'prazo de restauração excedido')
        chunk=os.read(fd,65536)
        if not chunk:break
        count+=len(chunk);require(count<=i.st_size,'arquivo cifrado mudou');h.update(chunk)
    j=os.fstat(fd)
    def proof(value):return (value.st_dev,value.st_ino,value.st_size,value.st_mtime_ns,value.st_ctime_ns,value.st_nlink)
    require(count==i.st_size and h.hexdigest()==expected and proof(i)==proof(j),'digest ou arquivo cifrado divergente')
    os.lseek(fd,0,os.SEEK_SET)
    return proof(i)

def staged_restore(identity,job,admitted,*,site_ids,ring,keyid,boundary,cipher_fd,expected,app=APP,guard=None):
    require(os.geteuid()==0 and callable(boundary),'restauração exige coordenador root')
    if guard is not None:guard({})
    validate(identity,job,admitted)
    require(type(expected) is dict and set(expected)=={'site','archive_id','cipher_sha256','manifest_sha256','files','bytes'}
            and expected['site']==identity and all(type(expected[k]) is str and HASH.fullmatch(expected[k]) for k in ('archive_id','cipher_sha256','manifest_sha256'))
            and type(expected['files']) is int and 0<=expected['files']<=4096 and type(expected['bytes']) is int and 0<=expected['bytes']<=admitted,
            'recibo de backup divergente')
    require(site_ids[0]==identity['uid'] and site_ids[1]>0 and boundary(None) is True,'fronteira reservada não comprovada')
    cipher_ids=cipher_account(identity);require_only_uid_process(cipher_ids[0])
    deadline=time.monotonic()+120
    plain_limit,cipher_limit=limits(admitted);reference=encrypted_proof(cipher_fd,expected['cipher_sha256'],cipher_limit,deadline=deadline)
    target=ROOT/job/'snapshot';parent=target.parent.lstat();info=target.lstat()
    require(target.resolve()==target and stat.S_ISDIR(parent.st_mode) and parent.st_uid==0 and stat.S_IMODE(parent.st_mode)==0o711
            and stat.S_ISDIR(info.st_mode) and info.st_uid==site_ids[0] and info.st_gid==site_ids[1]
            and stat.S_IMODE(info.st_mode)==0o700 and not any(target.iterdir()),'candidato de restauração inseguro')
    identity_raw=json.dumps(identity,sort_keys=True,separators=(',',':'))
    context=hashlib.sha256(identity_raw.encode('ascii')).hexdigest()
    cli=trusted_entry(app,'src/bin/site-backup-cipher.php');worker=trusted_entry(app,'installer/debian/site_backup_restore_worker.py')
    def remaining():
        require(time.monotonic()<deadline,'prazo de restauração excedido')
        return deadline
    def cipher(mode,output):
        remaining();require_only_uid_process(cipher_ids[0]);require(boundary(None) is True,'fronteira reservada perdeu prova')
        if guard is not None:guard({})
        key=ring.open_verified(identity,keyid);reader=None;proc=None
        try:
            reader=os.open('/proc/self/fd/'+str(cipher_fd),os.O_RDONLY|os.O_CLOEXEC)
            i=os.fstat(reader);require((i.st_dev,i.st_ino,i.st_size,i.st_mtime_ns,i.st_ctime_ns,i.st_nlink)==reference,'descritor cifrado divergente')
            proc=spawn(cipher_ids,(key,),[PHP,cli,mode,context],limit=plain_limit,stdin=reader,stdout=output)
        finally:
            os.close(key)
            if reader is not None:os.close(reader)
        try:poll_child(proc,cipher_ids[0],deadline=remaining(),guard=guard)
        finally:terminate(proc)
    decoded=None;gate_r=gate_w=None;proc=None
    try:
        check=os.memfd_create('cdns-restore-check',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
        try:cipher('verify',check);require(os.fstat(check).st_size==0,'verificador emitiu plaintext')
        finally:os.close(check)
        decoded=os.memfd_create('cdns-restore-stage',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
        cipher('decode-stage',decoded)
        require(0<os.fstat(decoded).st_size<=plain_limit,'arquivo decodificado excede limite')
        fcntl.fcntl(decoded,fcntl.F_ADD_SEALS,seals());require(fcntl.fcntl(decoded,fcntl.F_GET_SEALS)==seals(),'arquivo não selado')
        os.lseek(decoded,0,os.SEEK_SET)
        require(encrypted_proof(cipher_fd,expected['cipher_sha256'],cipher_limit,deadline=deadline)==reference,'arquivo cifrado mudou')
        require(boundary(None) is True,'fronteira reservada perdeu prova')
        if guard is not None:guard({})
        gate_r,gate_w=os.pipe()
        proc=spawn(site_ids,(decoded,gate_r),[PYTHON,'-I','-B',worker,identity_raw,job,str(admitted),expected['manifest_sha256'],str(info.st_dev),str(info.st_ino)],
                   limit=plain_limit,stdout=subprocess.PIPE)
        os.close(gate_r);gate_r=None
        wait_ready(proc.stdout.fileno(),min(remaining(),time.monotonic()+15))
        process=(proc.pid,process_start(Path('/proc')/str(proc.pid)))
        require(boundary(process) is True,'UID de restauração inconclusivo')
        if guard is not None:guard({proc.pid:site_ids[0]})
        require(os.write(gate_w,b'1')==1,'prova de restauração interrompida')
        poll_child(proc,site_ids[0],deadline=remaining(),guard=guard)
        proof=receipt(proc.stdout.fileno())
        require(proof=={'files':expected['files'],'total_bytes':expected['bytes'],'manifest_sha256':expected['manifest_sha256']}
                and boundary(None) is True,'recibo de restauração divergente')
        final=target.lstat();require((final.st_dev,final.st_ino)==(info.st_dev,info.st_ino) and final.st_uid==site_ids[0]
                                    and stat.S_IMODE(final.st_mode)==0o700,'candidato final divergente')
        return proof
    finally:
        for fd in (gate_r,gate_w,decoded):
            if fd is not None:os.close(fd)
        terminate(proc)
        if proc is not None and proc.stdout is not None:proc.stdout.close()
