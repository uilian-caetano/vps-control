"""Root orchestration of a reserved site's encrypted candidate; no publication.

Caller holds shared account/hosting/update/component locks, owns job-private
stage and ciphertext candidate, approves exact identity and capacity, and
supplies authoritative reserved-boundary proof. This pipeline never reads
plaintext or key contents in the coordinator. It creates no persistent keys.
"""
import fcntl,hashlib,json,os,re,select,stat,subprocess,time
from pathlib import Path
from site_backup_cgroup import ChildDisappeared
from site_backup_child import APP,PHP,PYTHON,spawn,terminate,trusted_entry
from site_backup_keyring import cipher_account
from site_backup_manifest import MAX_ARCHIVE,MAX_TOTAL
from site_backup_quiescence import process_start,require_only_uid_process
from site_backup_stream_worker import validate
from site_hosting_transaction import require

def seals():
    require(all(hasattr(fcntl,x) for x in ('F_SEAL_SEAL','F_SEAL_GROW','F_SEAL_SHRINK','F_SEAL_WRITE','F_ADD_SEALS','F_GET_SEALS')) and hasattr(os,'memfd_create'),'selos de memória indisponíveis')
    return fcntl.F_SEAL_SEAL|fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_WRITE
MIB=1024*1024
def limits(admitted):
    require(type(admitted) is int and 0<admitted<=MAX_TOTAL,'capacidade de backup inválida')
    # ZIP needs bounded entry and central directory overhead even for very
    # small datasets. Envelope adds at most 1MiB overhead.
    plain=min(MAX_ARCHIVE,admitted+8*MIB)
    return plain,plain+MIB

def admission(admitted,available_kib,run_free,archive_free,*,workers,python_mib,optional_mib):
    plain,cipher=limits(admitted)
    require(all(type(n) is int and n>=0 for n in (available_kib,run_free,archive_free,workers,python_mib,optional_mib)),
            'capacidade de backup inconclusiva')
    reserve=(320+64*workers+python_mib+optional_mib+96)*MIB
    # Snapshot and sealed decoded stream can coexist. Do not count swap.
    require(available_kib*1024>=reserve+admitted+plain and run_free>=admitted+4*MIB
            and archive_free>=cipher+4*MIB,'memória ou espaço insuficiente para backup')
    return plain,cipher

def wait_ready(fd,deadline):
    require(select.select([fd],[],[],max(0,deadline-time.monotonic()))[0] and os.read(fd,6)==b'ready\n',
            'produtor de backup não iniciou')
def prove_disappeared(process,deadline):
    # A task exits its cgroup slightly before waitpid observes its exit.
    # Wait only for the exact missing child; no grace for any other violation.
    timeout=min(.25,max(0,deadline-time.monotonic()))
    try:result=process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        require(False,'filho ausente permanece em execução')
    require(result==0,'filho de backup recusou operação')

def poll_child(process,uid,*,deadline,guard=None):
    # Poll exact UID while child alive, then independently prove idle. A
    # disappearing process is allowed only once its own exit is observed.
    if process.poll() is not None:
        require(process.returncode==0,'filho de backup recusou operação');require_only_uid_process(uid)
        if guard is not None:guard({})
        return
    try:identity=(process.pid,process_start(Path('/proc')/str(process.pid)))
    except FileNotFoundError:
        require(process.poll()==0,'filho de backup não comprovado');require_only_uid_process(uid)
        if guard is not None:guard({})
        return
    while process.poll() is None:
        require(time.monotonic()<deadline,'prazo de backup excedido')
        try:require_only_uid_process(uid,identity)
        except (OSError,RuntimeError):
            if process.poll() is None:raise
        else:
            if guard is not None:
                try:guard({process.pid:uid})
                except ChildDisappeared as exc:
                    require(exc.pids=={process.pid},'filho ausente divergente')
                    prove_disappeared(process,deadline)
        time.sleep(.05)
    require(process.returncode==0,'filho de backup recusou operação')
    require_only_uid_process(uid)
    if guard is not None:guard({})

def poll_pair(a,site_uid,site_proof,b,cipher_uid,cipher_proof,*,deadline,guard=None):
    # A valid producer and cipher must be the only two relevant UID processes
    # throughout the held gate, not merely after each one finishes.
    pending=[(a,site_uid,site_proof),(b,cipher_uid,cipher_proof)]
    while pending:
        require(time.monotonic()<deadline,'prazo de backup excedido')
        for proc,uid,proof in pending[:]:
            if proc.poll() is None:
                try:require_only_uid_process(uid,proof)
                except (OSError,RuntimeError):
                    if proc.poll() is None:raise
            if proc.poll() is not None:
                require(proc.returncode==0,'filho de backup recusou operação')
                require_only_uid_process(uid);pending.remove((proc,uid,proof))
        if guard is not None:
            while True:
                try:guard({proc.pid:uid for proc,uid,_ in pending});break
                except ChildDisappeared as exc:
                    require(bool(exc.pids) and exc.pids<={proc.pid for proc,_,_ in pending},
                            'filho ausente divergente')
                    for proc,uid,proof in pending[:]:
                        if proc.pid in exc.pids:
                            prove_disappeared(proc,deadline)
                            require_only_uid_process(uid)
                            pending.remove((proc,uid,proof))
        if pending:time.sleep(.05)
    return True

def receipt(fd,*,limit=256):
    value=os.read(fd,limit+1)
    require(0<len(value)<=limit and value.endswith(b'\n') and os.read(fd,1)==b'','recibo de backup inválido')
    result=json.loads(value)
    require(type(result) is dict,'recibo inválido')
    return result

def capture(identity,job,admitted,*,site_ids,ring,keyid,boundary,cipher_fd,app=APP,guard=None,deadline=None,extended_sqlite=False):
    """Produce encrypted candidate and verify manifest under nonroot UID.
    cipher_fd is a root-held exclusive, empty regular file. No output paths
    from web input. boundary(worker=None) must re-prove actual reserved site.
    """
    seal_flags=seals()
    if deadline is None:deadline=time.monotonic()+120
    require(deadline>time.monotonic(),'prazo de backup excedido')
    if guard is not None:guard({})
    require(os.geteuid()==0 and callable(boundary) and type(extended_sqlite) is bool,'backup exige coordenador root')
    validate(identity,job,admitted)
    require(site_ids[0]==identity['uid'] and site_ids[1]>0,'UID do site divergente')
    cipher_ids=cipher_account(identity)
    original=os.fstat(cipher_fd)
    require(stat.S_ISREG(original.st_mode) and original.st_uid==0 and original.st_nlink==1
            and stat.S_IMODE(original.st_mode)==0o600 and original.st_size==0,'candidato cifrado inseguro')
    require(boundary(None) is True,'origem de backup não comprovada')
    require_only_uid_process(cipher_ids[0])
    plain_limit,cipher_limit=limits(admitted)
    raw=json.dumps(identity,sort_keys=True,separators=(',',':'))
    context=hashlib.sha256(raw.encode('ascii')).hexdigest()
    worker=trusted_entry(app,'installer/debian/site_backup_stream_worker.py')
    cli=trusted_entry(app,'src/bin/site-backup-cipher.php')
    verify=trusted_entry(app,'installer/debian/site_backup_verify_worker.py')
    gate_r,gate_w=os.pipe();receipt_r,receipt_w=os.pipe();a=b=None;decoded=None
    def call(mode,output):
        require_only_uid_process(cipher_ids[0])
        require(time.monotonic()<deadline,'prazo de backup excedido')
        if guard is not None:guard({})
        key=ring.open_verified(identity,keyid);reader=None
        try:
            reader=os.open('/proc/self/fd/'+str(cipher_fd),os.O_RDONLY|os.O_CLOEXEC)
            info=os.fstat(reader);reference=os.fstat(cipher_fd)
            require((info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)==
                    (reference.st_dev,reference.st_ino,reference.st_size,reference.st_mtime_ns)
                    and fcntl.fcntl(reader,fcntl.F_GETFL)&os.O_ACCMODE==os.O_RDONLY,
                    'descritor cifrado não comprovado')
            proc=spawn(cipher_ids,(key,),[PHP,cli,mode,context],limit=plain_limit,stdin=reader,stdout=output)
        finally:
            os.close(key)
            if reader is not None:os.close(reader)
        try:poll_child(proc,cipher_ids[0],deadline=deadline,guard=guard)
        finally:terminate(proc)
    try:
        a=spawn(site_ids,(gate_r,receipt_w),[PYTHON,'-I','-B',worker,raw,job,str(admitted)]+(['--extended-sqlite'] if extended_sqlite else []),
                limit=plain_limit,stdout=subprocess.PIPE)
        os.close(gate_r);gate_r=None;os.close(receipt_w);receipt_w=None
        wait_ready(receipt_r,min(deadline,time.monotonic()+15))
        if guard is not None:guard({a.pid:site_ids[0]})
        proof=(a.pid,process_start(Path('/proc')/str(a.pid)))
        require(boundary(proof) is True,'processo de captura inconclusivo')
        key=ring.open_verified(identity,keyid)
        try:b=spawn(cipher_ids,(key,),[PHP,cli,'encrypt',context],limit=cipher_limit,stdin=a.stdout,stdout=cipher_fd)
        finally:os.close(key)
        a.stdout.close()
        cipher_proof=(b.pid,process_start(Path('/proc')/str(b.pid)))
        require_only_uid_process(cipher_ids[0],cipher_proof)
        if guard is not None:guard({a.pid:site_ids[0],b.pid:cipher_ids[0]})
        require(os.write(gate_w,b'1')==1,'prova de captura interrompida')
        poll_pair(a,site_ids[0],proof,b,cipher_ids[0],cipher_proof,deadline=deadline,guard=guard)
        recorded=receipt(receipt_r)
        require(set(recorded)=={'files','total_bytes'} and type(recorded['files']) is int and 0<=recorded['files']<=4096
                and type(recorded['total_bytes']) is int and 0<=recorded['total_bytes']<=admitted,'recibo divergente')
        require(boundary(None) is True,'origem após captura inconclusiva')
        os.fsync(cipher_fd);current=os.fstat(cipher_fd)
        require((current.st_dev,current.st_ino)==(original.st_dev,original.st_ino)
                and current.st_nlink==1 and 0<current.st_size<=cipher_limit,'candidato cifrado divergente')
        check=os.memfd_create('vps-control-backup-check',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
        try:
            call('verify',check);require(os.fstat(check).st_size==0,'verificador emitiu plaintext')
        finally:os.close(check)
        decoded=os.memfd_create('vps-control-backup-verify',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
        call('decode-stage',decoded)
        require(0<os.fstat(decoded).st_size<=plain_limit,'arquivo decodificado excede capacidade')
        fcntl.fcntl(decoded,fcntl.F_ADD_SEALS,seal_flags)
        require(fcntl.fcntl(decoded,fcntl.F_GET_SEALS)==seal_flags,'arquivo decodificado não selado')
        os.lseek(decoded,0,os.SEEK_SET)
        require(time.monotonic()<deadline,'prazo de backup excedido')
        if guard is not None:guard({})
        proc=spawn(site_ids,(decoded,),[PYTHON,'-I','-B',verify,raw],limit=plain_limit,stdout=subprocess.PIPE)
        try:
            # Fixed verifier writes at most 256 bytes; wait before bounded read.
            poll_child(proc,site_ids[0],deadline=deadline,guard=guard)
            result=receipt(proc.stdout.fileno())
        finally:terminate(proc);proc.stdout.close()
        require(set(result)=={'files','total_bytes','manifest_sha256'} and
                type(result['manifest_sha256']) is str and re.fullmatch(r'[a-f0-9]{64}',result['manifest_sha256'])
                and {k:result[k] for k in recorded}==recorded and boundary(None) is True,'manifesto verificado divergente')
        # Ciphertext is the only archive read by the privileged orchestrator.
        os.lseek(cipher_fd,0,os.SEEK_SET);h=hashlib.sha256();count=0
        while True:
            require(time.monotonic()<deadline,'prazo de backup excedido')
            chunk=os.read(cipher_fd,65536)
            if not chunk:break
            count+=len(chunk);require(count<=current.st_size,'candidato cifrado mudou')
            h.update(chunk)
        final=os.fstat(cipher_fd)
        require(count==current.st_size and (final.st_dev,final.st_ino,final.st_size,final.st_mtime_ns,final.st_ctime_ns,final.st_nlink)==
                (current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns,current.st_ctime_ns,current.st_nlink),'candidato cifrado mudou')
        return {'site':identity,'archive_id':hashlib.sha256((job+context).encode()).hexdigest(),
                'cipher_sha256':h.hexdigest(),'manifest_sha256':result['manifest_sha256'],
                'files':recorded['files'],'bytes':recorded['total_bytes']}
    finally:
        for fd in (gate_r,gate_w,receipt_r,receipt_w,decoded):
            if fd is not None:os.close(fd)
        terminate(a);terminate(b)
        if a is not None and a.stdout is not None:a.stdout.close()
