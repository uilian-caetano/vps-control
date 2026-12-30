"""Fixed site UID copy from authenticated private staging; no arbitrary paths."""
import json,os,pwd,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_backup_stream_worker import ROOT,validate,gate
from site_backup_restore_materialize import materialize
from site_hosting_transaction import require

def worker(identity,job,limit,expected,source_inode,target_inode):
    spec=validate(identity,job,limit);user=pwd.getpwnam(spec.user)
    require(os.geteuid()==user.pw_uid==identity["uid"] and os.getegid()==user.pw_gid
            and set(os.getgroups())<={user.pw_gid},"UID de materialização divergente")
    source=ROOT/job/"snapshot"
    candidate=Path(spec.root).parent/(".restore-"+job)/"candidate"
    for parent in (source.parent,candidate.parent):
        info=parent.lstat()
        require(parent.resolve()==parent and info.st_uid==info.st_gid==0 and info.st_mode&0o7777==0o711,
                "pai de restauração inseguro")
    require(os.write(1,b"ready\n")==6,"recibo inicial interrompido")
    guard=gate(3)
    result=materialize(source,candidate,identity,expected,guard=guard,max_bytes=limit,
                       source_inode=source_inode,target_inode=target_inode)
    raw=(json.dumps(result,sort_keys=True,separators=(",",":"))+"\n").encode("ascii")
    require(len(raw)<=256 and os.write(1,raw)==len(raw),"recibo de materialização interrompido")

def main():
    try:
        require(len(sys.argv)==9 and len(sys.argv[1])<=1024 and all(x.isascii() and x.isdigit() for x in (sys.argv[3],*sys.argv[5:])),
                "pedido de materialização inválido")
        worker(json.loads(sys.argv[1]),sys.argv[2],int(sys.argv[3]),sys.argv[4],
               tuple(map(int,sys.argv[5:7])),tuple(map(int,sys.argv[7:9])))
        return 0
    except BaseException:
        sys.stderr.write("Materialização recusada.\n");return 1
if __name__=="__main__":sys.exit(main())
