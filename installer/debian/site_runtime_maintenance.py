"""Separate, explicitly authorized schema-6 maintenance, never code updater.

Root verifies both releases and the exact plan, holds maintenance/account
locks. A panel-UID subprocess takes BEGIN IMMEDIATE, makes a consistent
SQLite backup, then waits for root to verify and durably copy that backup
before applying the schema change. No automatic restore overwrites later
writes. Incomplete attempts require review. No UI/queue dispatch yet.
"""
import argparse,fcntl,hashlib,json,os,pwd,re,select,sqlite3,stat,subprocess,sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind_site_inventory as inventory
from site_hosting_transaction import require,directory,journal,sync_directory
from release_compatibility import compatible_pair,APP
from site_runtime_schema import plan as schema_plan,apply_in_transaction,validate_db,evidence
from site_publication_journal import JOB
from github_qa_deploy import QUEUE

MINIMUM=192
STATE=Path("/var/lib/vps-control-hosting/schema6")
DB=inventory.DATABASE
DIGEST=re.compile("[a-f0-9]{64}\\Z")
LIMIT=128*1024*1024


def wire(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"))


def pending_jobs(exclude=None):
    require(exclude is None or (isinstance(exclude,str) and JOB.fullmatch(exclude)),"job invalido")
    directory(QUEUE.parent)
    for pattern in ("*.hosting-request","*.data-request","*.component-request","*.sftp-request","*.qa-request","*.request"):
        if any(path.name!=str(exclude)+".hosting-request" for path in QUEUE.glob(pattern)):
            return True
    return False


def root_plan(job=None):
    require(os.geteuid()==0,"root obrigatorio")
    require(not pending_jobs(job),"operacoes pendentes")
    pair=compatible_pair(MINIMUM)
    inventory.safe_database(DB)
    with closing(inventory.connect(DB,True)) as db:
        db.execute("BEGIN")
        value=schema_plan(db)
    result={**value,"active_build":pair["active"],"rollback_build":pair["rollback"]}
    return {**result,"approval":hashlib.sha256(wire(result).encode("ascii")).hexdigest()}


def stage_name(job):
    require(isinstance(job,str) and JOB.fullmatch(job),"job invalido")
    return DB.parent/("schema6-stage-"+job)


def panel_stage(path,uid):
    info=path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid and stat.S_IMODE(info.st_mode)==0o700
            and not any(path.iterdir()),"staging privado divergente")
    return info


def child(job,expected):
    require(isinstance(expected,str) and DIGEST.fullmatch(expected),"plano invalido")
    owner=pwd.getpwnam(inventory.PANEL)
    require(os.geteuid()==owner.pw_uid,"conta painel obrigatoria")
    path=stage_name(job);panel_stage(path,owner.pw_uid)
    target=path/"panel.sqlite3";inventory.safe_database(DB)
    with closing(inventory.connect(DB,False)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
            require(schema_plan(db)["digest"]==expected,"inventario mudou")
            # A separate read connection observes the pre-migration snapshot
            # while this transaction holds the SQLite write reservation.
            fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
            with closing(inventory.connect(DB,True)) as source,closing(sqlite3.connect(target,timeout=5)) as saved:
                source.backup(saved);saved.execute("PRAGMA foreign_keys=ON")
                require(schema_plan(saved)["digest"]==expected,"backup SQLite divergente")
            info=target.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_uid==owner.pw_uid and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600
                    and 0<info.st_size<=LIMIT,"backup SQLite inseguro")
            with target.open("rb") as stream:os.fsync(stream.fileno());checksum=hashlib.file_digest(stream,"sha256").hexdigest()
            sync_directory(path)
            print(wire({"status":"backup-ready","digest":expected,"sha256":checksum}),flush=True)
            # EOF, invalid authorization, timeout/termination by parent all
            # leave the transaction uncommitted.
            require(sys.stdin.readline(128).strip()=="APPLY "+expected,"backup nao confirmado")
            value=apply_in_transaction(db,expected)
            db.commit();print(wire({"status":"done","digest":value["digest"]}),flush=True)
        except BaseException:
            db.rollback();raise


def line(process,timeout=45):
    fd=process.stdout.fileno();buffer=b""
    import time
    deadline=time.monotonic()+timeout
    while len(buffer)<=4096:
        remaining=deadline-time.monotonic()
        require(remaining>0 and select.select([fd],[],[],remaining)[0],"processo de backup expirou")
        byte=os.read(fd,1)
        require(bool(byte),"processo de backup interrompido")
        if byte==b"\n":return json.loads(buffer)
        buffer+=byte
    raise RuntimeError("resposta de backup invalida")


def copy_backup(stage,stage_info,uid,target,expected_sha):
    """Copy only the exact owner-private staged SQLite from a bound dirfd."""
    dirfd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        info=os.fstat(dirfd)
        require((info.st_dev,info.st_ino,info.st_uid,stat.S_IMODE(info.st_mode))==
                (stage_info.st_dev,stage_info.st_ino,uid,0o700),"staging alterado")
        fd=os.open("panel.sqlite3",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dirfd)
        try:
            before=os.fstat(fd)
            require(stat.S_ISREG(before.st_mode) and before.st_uid==uid and before.st_nlink==1
                    and stat.S_IMODE(before.st_mode)==0o600 and 0<before.st_size<=LIMIT,"backup SQLite inseguro")
            out=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
            try:
                h=hashlib.sha256();size=0
                with os.fdopen(out,"wb",closefd=False) as output:
                    while True:
                        block=os.read(fd,1024*1024)
                        if not block:break
                        size+=len(block);require(size<=LIMIT,"backup excede limite")
                        h.update(block);output.write(block)
                    output.flush();os.fsync(out)
                after=os.fstat(fd)
                require(size==before.st_size==after.st_size and before.st_mtime_ns==after.st_mtime_ns
                        and h.hexdigest()==expected_sha,"backup mudou ou hash divergiu")
            finally:os.close(out)
        finally:os.close(fd)
    finally:os.close(dirfd)
    sync_directory(target.parent)
    return expected_sha


def cleanup_stage(stage,stage_info,uid,checksum):
    """Remove only the exact panel-owned temporary backup, never follow links."""
    dirfd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        info=os.fstat(dirfd)
        require((info.st_dev,info.st_ino,info.st_uid,stat.S_IMODE(info.st_mode))==
                (stage_info.st_dev,stage_info.st_ino,uid,0o700) and os.listdir(dirfd)==["panel.sqlite3"],
                "staging exige revisao")
        fd=os.open("panel.sqlite3",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dirfd)
        try:
            body=os.fstat(fd)
            require(stat.S_ISREG(body.st_mode) and body.st_uid==uid and body.st_nlink==1
                    and stat.S_IMODE(body.st_mode)==0o600 and 0<body.st_size<=LIMIT,"staging inseguro")
            with os.fdopen(fd,"rb",closefd=False) as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
            current=os.stat("panel.sqlite3",dir_fd=dirfd,follow_symlinks=False)
            require(digest==checksum and (body.st_dev,body.st_ino,body.st_mtime_ns)==
                    (current.st_dev,current.st_ino,current.st_mtime_ns),"staging mudou")
            os.unlink("panel.sqlite3",dir_fd=dirfd)
        finally:os.close(fd)
        os.fsync(dirfd)
    finally:os.close(dirfd)
    current=stage.lstat()
    require((current.st_dev,current.st_ino)==(stage_info.st_dev,stage_info.st_ino),"staging mudou")
    stage.rmdir();sync_directory(stage.parent)


def apply(approval,job,*,confirm=False):
    require(confirm is True and os.geteuid()==0 and isinstance(approval,str) and DIGEST.fullmatch(approval)
            and Path(__file__).resolve().parent==APP/"installer/debian","confirmacao root e release instalada obrigatorias")
    from activate_hosting_site import LOCK
    from provision_site_account import state_lock
    owner=pwd.getpwnam(inventory.PANEL);stage=stage_name(job)
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);account=None
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        value=root_plan(job);require(value["approval"]==approval,"plano aprovado mudou")
        directory(STATE.parent);STATE.mkdir(mode=0o700,exist_ok=True);directory(STATE,private=True)
        # Never overwrite an earlier attempt. Review an interrupted
        # migration instead of restoring the DB or retrying.
        require(not any(STATE.iterdir()),"migracao anterior exige revisao")
        parent=DB.parent.lstat()
        require(stat.S_ISDIR(parent.st_mode) and parent.st_uid==owner.pw_uid and stat.S_IMODE(parent.st_mode)==0o700,
                "diretorio privado painel divergente")
        require(not os.path.lexists(stage),"staging ocupado")
        stage.mkdir(mode=0o700);os.chown(stage,owner.pw_uid,owner.pw_gid);stage.chmod(0o700)
        stage_info=panel_stage(stage,owner.pw_uid)
        folder=STATE/job;folder.mkdir(mode=0o700);directory(folder,private=True)
        marker=folder/"transaction.json";backup=folder/"panel.sqlite3"
        record={"status":"preparing","plan":value,"backup_sha256":None}
        journal(marker,record,initial=True)
        proc=None
        try:
            proc=subprocess.Popen(["/usr/sbin/runuser","-u",inventory.PANEL,"--","/usr/bin/python3","-I","-B",
                                   str(Path(__file__).resolve()),"child",job,value["digest"]],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
            response=line(proc)
            require(isinstance(response,dict) and set(response)=={"status","digest","sha256"}
                    and response["status"]=="backup-ready" and response["digest"]==value["digest"]
                    and isinstance(response["sha256"],str) and DIGEST.fullmatch(response["sha256"]),"prova backup invalida")
            checksum=copy_backup(stage,stage_info,owner.pw_uid,backup,response["sha256"])
            with closing(inventory.connect(backup,True)) as saved:
                require(schema_plan(saved)["digest"]==value["digest"],"backup root nao corresponde ao plano")
                before=evidence(saved)
            record.update(status="backup-verified",backup_sha256=checksum);journal(marker,record)
            # Recheck queue; the child cannot commit before root confirms.
            require(not pending_jobs(job),"operacao pendente durante backup")
            output,_=proc.communicate(input=("APPLY "+value["digest"]+"\n").encode("ascii"),timeout=45)
            require(proc.returncode==0 and json.loads(output)=={"status":"done","digest":value["digest"]},"migracao nao confirmada")
            inventory.safe_database(DB)
            with closing(inventory.connect(DB,True)) as database:
                validate_db(database,6)
                require(evidence(database)==before,"inventario apos migracao divergente")
            # Retain private root backup. Remove only the exact known
            # panel-owned staging directory's verified copy.
            cleanup_stage(stage,stage_info,owner.pw_uid,checksum)
            record.update(status="done");journal(marker,record)
            return {"status":"done","from":5,"to":6,"sites":value["sites"]}
        except BaseException:
            if proc is not None and proc.poll() is None:
                # Closing stdin cancels before authorization. After it, the
                # SQLite transaction is atomic; preserve evidence regardless.
                if proc.stdin and not proc.stdin.closed:proc.stdin.close()
                try:proc.wait(timeout=8)
                except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=5)
            record.update(status="review");journal(marker,record)
            raise
    finally:
        if account is not None:os.close(account)
        os.close(fd)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("plan","apply","child"));parser.add_argument("job",nargs="?");parser.add_argument("digest",nargs="?");parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    try:
        if args.action=="plan":
            require(not args.confirm and args.digest is None,"argumentos invalidos");print(wire(root_plan(args.job)))
        elif args.action=="child":
            require(not args.confirm,"argumentos invalidos");child(args.job,args.digest)
        else:print(wire(apply(args.digest,args.job,confirm=args.confirm)))
    except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError):
        sys.exit("FALHA: manutencao schema6 recusada; preserve backup e revise estado.")
