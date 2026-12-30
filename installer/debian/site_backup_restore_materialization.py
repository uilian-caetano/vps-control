"""Root coordinator for one authenticated candidate, no service/queue action.
Caller holds authoritative locks, reserved boundary and exact archive receipt.
Returns private candidate paths and inode identities for journaled promotion.
"""
import json,os,pwd,stat,subprocess,time
from pathlib import Path
from site_backup_child import APP,PYTHON,spawn,terminate,trusted_entry
from site_backup_pipeline import poll_child,receipt,wait_ready
from site_backup_quiescence import process_start
from site_backup_stream_worker import ROOT,validate
from site_backup_maintenance import exact_folder,free
from site_hosting_transaction import require,sync_directory

def materialize_authenticated(identity,job,admitted,recovered,*,boundary,guard,app=APP,on_created=None):
    spec=validate(identity,job,admitted)
    user=pwd.getpwnam(spec.user);ids=(user.pw_uid,user.pw_gid)
    require(os.geteuid()==0 and ids[0]==identity["uid"] and callable(boundary) and callable(guard)
            and (on_created is None or callable(on_created))
            and boundary(None) is True and guard({}) is True,"fronteira de materialização não comprovada")
    require(type(recovered) is dict and set(recovered)=={"files","total_bytes","manifest_sha256"}
            and type(recovered["total_bytes"]) is int and 0<=recovered["total_bytes"]<=admitted,
            "recibo autenticado divergente")
    root=Path(spec.root).parent;source=ROOT/job/"snapshot"
    source_id=exact_folder(source,0o700,ids[0])
    require(root.resolve()==root and stat.S_ISDIR(root.lstat().st_mode)
            and root.lstat().st_uid==ids[0] and free(root)>=admitted+4*1024*1024
            and source.lstat().st_gid==ids[1],"origem ou espaço de restauração divergente")
    wrapper=root/(".restore-"+job);wrapper.mkdir(mode=0o711);wrapper.chmod(0o711)
    wrapper_id=exact_folder(wrapper,0o711)
    candidate=wrapper/"candidate";candidate.mkdir(mode=0o700);os.chown(candidate,*ids)
    candidate_id=exact_folder(candidate,0o700,ids[0])
    require(candidate_id[0]==root.lstat().st_dev,"candidato em outro filesystem")
    sync_directory(wrapper);sync_directory(root)
    if on_created is not None:
        require(on_created(wrapper_id,candidate_id) is True and exact_folder(wrapper,0o711)==wrapper_id
                and exact_folder(candidate,0o700,ids[0])==candidate_id,"recibo inicial de materialização divergente")
    r,w=os.pipe();proc=None
    try:
        worker=trusted_entry(app,"installer/debian/site_backup_restore_materialize_worker.py")
        proc=spawn(ids,(r,),[PYTHON,"-I","-B",worker,json.dumps(identity),job,str(admitted),recovered["manifest_sha256"],
                           *map(str,source_id),*map(str,candidate_id)],limit=admitted,stdout=subprocess.PIPE)
        os.close(r);r=None
        wait_ready(proc.stdout.fileno(),time.monotonic()+10)
        require(boundary((proc.pid,process_start(Path("/proc")/str(proc.pid)))) is True
                and guard({proc.pid:ids[0]}) is True,"processo de materialização inconclusivo")
        require(os.write(w,b"1")==1,"prova de materialização interrompida")
        poll_child(proc,ids[0],deadline=time.monotonic()+45,guard=guard)
        require(receipt(proc.stdout.fileno())==recovered and boundary(None) is True and guard({}) is True
                and exact_folder(wrapper,0o711)==wrapper_id and exact_folder(candidate,0o700,ids[0])==candidate_id,
                "materialização não comprovada")
        return wrapper,candidate,wrapper_id,candidate_id
    finally:
        if r is not None:os.close(r)
        os.close(w);terminate(proc)
        if proc is not None and proc.stdout is not None:proc.stdout.close()
