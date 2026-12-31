"""Read-only proof for a future dedicated no-swap backup worker.

A host may retain swap. Only the exact, nondelegated service cgroup and its
children can handle plaintext. No cgroup/mount/systemd write or activation.
The service must use ProtectControlGroups=yes and a finite memory cap.
A real disposable service test is required before enabling this path.
"""
import os,re,stat
from pathlib import Path
from site_hosting_transaction import require,TransactionError

MEM=1024*1024
UNIT="/system.slice/vps-control-site-backup-worker.service"
RESTORE_UNIT="/system.slice/vps-control-site-restore-worker.service"
ACTIVE_UNIT="/system.slice/vps-control-site-active-backup-worker.service"
ACTIVE_RESTORE_UNIT="/system.slice/vps-control-site-active-restore-worker.service"

def allowed_unit(unit):
    require(unit in (UNIT,RESTORE_UNIT,ACTIVE_UNIT,ACTIVE_RESTORE_UNIT),"unidade de backup/restauração inválida")
    return unit
ROOT=Path("/sys/fs/cgroup")
DECIMAL=re.compile(r"(0|[1-9][0-9]{0,18})\Z")

def membership(raw,unit=UNIT):
    allowed_unit(unit)
    require(type(raw) is str and raw.splitlines()==["0::"+unit],"cgroup de backup divergente")
    return unit

def scalar(raw):
    require(type(raw) is str and raw.endswith("\n") and DECIMAL.fullmatch(raw[:-1]),"limite cgroup inconclusivo")
    value=int(raw[:-1]);require(0<=value<2**63,"limite cgroup inconclusivo")
    return value

def read_small(path,limit=4096,*,allow_empty=False,owners=(0,)):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        before=os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid in owners and not before.st_mode&0o022,"arquivo de cgroup inseguro")
        data=bytearray()
        while True:
            chunk=os.read(fd,min(16384,limit+1-len(data)))
            if not chunk:break
            data.extend(chunk)
            require(len(data)<=limit,"arquivo de cgroup extenso")
        require((allow_empty or bool(data)),"arquivo de cgroup inconclusivo")
        return data.decode("ascii")
    finally:os.close(fd)

def limits(read):
    """All relevant limits must exist; no fallback to an unproven kernel."""
    require(read("cgroup.type")=="domain\n","cgroup de backup não é domínio")
    # A delegated/child hierarchy could let another process allocate or move
    # pages outside the proven group. This worker never delegates controllers.
    require(read("cgroup.subtree_control").strip()=="","cgroup de backup delegado")
    for metric in ("memory.swap.max","memory.swap.current","memory.zswap.max","memory.zswap.current"):
        require(scalar(read(metric))==0,"swap do serviço de backup não está isolada")
    maximum=scalar(read("memory.max"));current=scalar(read("memory.current"))
    require(128*MEM<=maximum<=512*MEM and current<maximum,"limite de RAM do worker não comprovado")
    return {"maximum":maximum,"current":current}

def admit(admitted,plain_limit,proof):
    require(type(admitted) is int and type(plain_limit) is int and admitted>0 and plain_limit>=admitted
            and type(proof) is dict and set(proof)=={"maximum","current"}
            and all(type(v) is int for v in proof.values()),"capacidade cgroup inválida")
    require(0<=proof["current"]<proof["maximum"] and
            proof["maximum"]-proof["current"]>=admitted+plain_limit+64*MEM,
            "capacidade do serviço de backup insuficiente")
    return True

def process_member(pid,uid=0,unit=UNIT):
    require(type(pid) is int and pid>0 and type(uid) is int and uid>=0,"PID/UID cgroup inválido")
    return membership(read_small(Path("/proc")/str(pid)/"cgroup",owners=(0,uid)),unit)==unit

def stage_mount(mountinfo,stage="/run/vps-control-site-backup"):
    """Require the exact private tmpfs mount, not an inherited /run tmpfs."""
    rows=[]
    for line in mountinfo.splitlines():
        fields=line.split(); require("-" in fields and len(fields)>8,"mountinfo inconclusivo")
        if fields[4]==stage:
            sep=fields.index("-")
            require(len(fields)>sep+3,"mountinfo inconclusivo")
            rows.append((fields[3],fields[sep+1],set(fields[5].split(",")),set(fields[sep+3].split(","))))
        require(not fields[4].startswith(stage+"/"),"mount aninhado no staging")
    require(len(rows)==1,"staging não é mount privado exato")
    root,fstype,flags,options=rows[0]
    require(root=="/" and fstype=="tmpfs" and {"rw","nodev","nosuid","noexec"}<=flags and "noswap" in options,
            "tmpfs sem swap e execução obrigatório")
    return True

def shmem_bytes(raw):
    rows=[line.split() for line in raw.splitlines() if line.startswith("shmem ")]
    require(len(rows)==1 and len(rows[0])==2,"contabilidade shmem inconclusiva")
    return scalar(rows[0][1]+"\n")

class ChildDisappeared(TransactionError):
    """Only an approved child is absent from the exact cgroup snapshot."""
    def __init__(self,pids):
        super().__init__("filho de backup ausente do cgroup")
        self.pids=frozenset(pids)

def exact_members(members,expected):
    require(all(x.isdecimal() for x in members),"inventário de cgroup inválido")
    actual=set(map(int,members));parent=os.getpid()
    require(parent in actual and actual<={parent,*expected},
            "cgroup de backup possui processo inesperado")
    missing=set(expected)-actual
    if missing:raise ChildDisappeared(missing)

def check_children(expected,*,unit=UNIT):
    """Caller holds each child alive with a readiness gate and checks exact starttime separately."""
    require(type(expected) is dict and all(type(pid) is int and pid>0 and type(uid) is int and uid>0
            for pid,uid in expected.items()) and os.getpid() not in expected,"filhos cgroup inválidos")
    folder=ROOT/allowed_unit(unit).lstrip("/")
    members=read_small(folder/"cgroup.procs").splitlines()
    exact_members(members,expected)
    for pid,uid in expected.items():
        try:require(process_member(pid,uid,unit),"filho fora do cgroup de backup")
        except (FileNotFoundError,ProcessLookupError):
            # cgroup.procs and /proc are separate snapshots. Permit only
            # exact disappearance, never an unknown member or changed cgroup.
            exact_members(read_small(folder/"cgroup.procs").splitlines(),expected)
            raise
    return limits(lambda name:read_small(folder/name,allow_empty=name=="cgroup.subtree_control"))

def prove(unit=UNIT):
    allowed_unit(unit)
    require(os.geteuid()==0 and process_member(os.getpid(),unit=unit),"worker de backup dedicado obrigatório")
    # Match the exact unified mount and exact non-symlink path. No named
    # user-controlled cgroup path or alternate mount is accepted.
    mounts=[]
    for line in read_small(Path("/proc/self/mountinfo"),256*1024).splitlines():
        fields=line.split();require("-" in fields,"mountinfo inconclusivo")
        if len(fields)>5 and fields[4]==str(ROOT):
            sep=fields.index("-");mounts.append((fields[3],fields[sep+1],fields[5].split(",")))
    require(len(mounts)==1 and mounts[0][0]=="/" and mounts[0][1]=="cgroup2" and "ro" in mounts[0][2],
            "cgroup2 protegido somente leitura obrigatório")
    folder=ROOT/unit.lstrip("/")
    require(folder.resolve()==folder,"cgroup de backup inseguro")
    for path in (ROOT,ROOT/"system.slice",folder):
        info=path.lstat();require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022,
                                 "diretório cgroup inseguro")
    value=limits(lambda name:read_small(folder/name,allow_empty=name=="cgroup.subtree_control"))
    members=read_small(folder/"cgroup.procs").splitlines()
    require(members==[str(os.getpid())],"cgroup de backup não está exclusivo antes da operação")
    return value


def plan_policy(proof,unit=UNIT):
    """Stable policy bind for a later approval; never hash ephemeral tmpfs inode
    or current usage. Both must be verified per invocation before plaintext."""
    require(type(proof) is dict and set(proof)=={"maximum","current"}
            and all(type(v) is int for v in proof.values()) and
            128*MEM<=proof["maximum"]<=512*MEM and 0<=proof["current"]<proof["maximum"],
            "capacidade do serviço de backup inconclusiva")
    return {"version":1,"unit":allowed_unit(unit),"memory_max":proof["maximum"],"swap_max":0,"zswap_max":0,
            "stage":"/run/vps-control-site-backup","tmpfs":"private-noswap-nodev-nosuid-noexec"}

def stage_identity(path=Path("/run/vps-control-site-backup"),*,expected_gid=0,empty=True):
    """Exact in-job identity; no adoption of durable or unknown paths."""
    require(path==Path("/run/vps-control-site-backup"),"staging divergente")
    stage_mount(read_small(Path("/proc/self/mountinfo"),256*1024),str(path))
    info=path.lstat()
    require(path.resolve()==path and stat.S_ISDIR(info.st_mode) and info.st_uid==0
            and info.st_gid==expected_gid and stat.S_IMODE(info.st_mode)==0o711
            and (not empty or not any(path.iterdir())),"staging anterior exige revisão")
    return (info.st_dev,info.st_ino)
