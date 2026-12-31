"""Proof of the native Certbot POSIX locks held by the hosting parent.
Read-only proof, not a substitute for acquiring certbot_locks in the parent.
Child must recheck before/after each mutation. No caller paths in production.
"""
import os,re,stat
from pathlib import Path
from site_backup_quiescence import process_start,process_uid
from site_hosting_transaction import require

HOSTING="/system.slice/vps-control-hosting-worker.service"
REVIEW="/system.slice/vps-control-site-backup-review.service"
PATHS=tuple(Path(x)/".certbot.lock" for x in ("/etc/letsencrypt","/var/lib/letsencrypt","/var/log/letsencrypt"))
BOOT=Path("/proc/sys/kernel/random/boot_id")
UUID=re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z")
DEC=re.compile(r"[0-9]{1,20}\Z")
DEVICE=re.compile(r"([0-9a-fA-F]{1,16}):([0-9a-fA-F]{1,16}):([0-9]{1,20})\Z")

def lock_rows(raw,pid,identities):
    require(type(raw) is str and len(raw)<=1024*1024 and type(pid) is int and pid>0
            and type(identities) is list and len(identities)==3,"prova de locks inválida")
    want={(os.major(dev),os.minor(dev),ino) for dev,ino in identities}
    require(len(want)==3,"inodes de locks duplicados")
    seen=set()
    for line in raw.splitlines():
        fields=line.split()
        # Waiting entries have an arrow; never regard them as a holder.
        if len(fields)!=8 or not DEC.fullmatch(fields[0].removesuffix(":")):continue
        match=DEVICE.fullmatch(fields[5])
        if match is None:continue
        key=(int(match[1],16),int(match[2],16),int(match[3]))
        if key not in want:continue
        require(fields[1:4]==["POSIX","ADVISORY","WRITE"] and fields[4]==str(pid)
                and fields[6:]==["0","EOF"] and key not in seen,"lock nativo de renovação divergente")
        seen.add(key)
    require(seen==want,"locks Certbot não comprovados no processo pai")
    return True

def file_ids(paths=PATHS):
    result=[]
    for path in paths:
        parent=path.parent.lstat();info=path.lstat()
        require(path.parent.resolve()==path.parent and stat.S_ISDIR(parent.st_mode) and parent.st_uid==0
                and not parent.st_mode&0o022 and stat.S_ISREG(info.st_mode) and info.st_uid==0
                and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600,"lock de renovação inseguro")
        result.append([info.st_dev,info.st_ino])
    return result

def parent_identity(pid,*,proc=Path("/proc"),unit=HOSTING,boot=BOOT):
    require(type(pid) is int and pid>0,"PID de origem inválido")
    path=proc/str(pid);bootid=boot.read_text().strip()
    require(UUID.fullmatch(bootid) and process_uid(path)==(0,0,0,0)
            and (path/"cgroup").read_text().splitlines()==["0::"+unit],"processo de origem não comprovado")
    return {"pid":pid,"start":process_start(path),"boot":bootid,"unit":unit}

def collect(pid=None):
    pid=os.getpid() if pid is None else pid
    value={**parent_identity(pid),"locks":file_ids()}
    require(prove(value),"locks de renovação não comprovados")
    return value

def _prove_unit(value,unit):
    require(type(value) is dict and set(value)=={"pid","start","boot","unit","locks"}
            and value["unit"]==unit,"recibo de locks inválido")
    identity={k:v for k,v in value.items() if k!="locks"}
    require(parent_identity(value["pid"],unit=unit)==identity and file_ids()==value["locks"],"origem ou locks mudaram")
    lock_rows(Path("/proc/locks").read_text(),value["pid"],value["locks"])
    require(parent_identity(value["pid"],unit=unit)==identity and file_ids()==value["locks"],"locks mudaram durante a prova")
    return True

def prove(value):
    # Original backup/restore handoffs continue to accept ONLY hosting parent.
    return _prove_unit(value,HOSTING)

def collect_review():
    value={**parent_identity(os.getpid(),unit=REVIEW),"locks":file_ids()}
    require(prove_review(value),"locks da revisão não comprovados")
    return value

def prove_review(value):
    # This separate proof is usable ONLY by the receipt reconciliation CLI.
    # It cannot authorize the original backup or restore handoff.
    return _prove_unit(value,REVIEW)
