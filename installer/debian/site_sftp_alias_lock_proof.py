"""Read-only proof that the exact SFTP worker still owns both native locks."""
import os,re,stat
from pathlib import Path
from site_backup_quiescence import process_start,process_uid
from site_sftp_alias_startup import execution
from site_hosting_transaction import require
from activate_hosting_site import LOCK as MAINTENANCE
from provision_site_account import LOCK as ACCOUNT

UNIT="/system.slice/vps-control-sftp-worker.service"
BOOT=Path("/proc/sys/kernel/random/boot_id")
LOCKS=(MAINTENANCE,ACCOUNT)
DEVICE=re.compile(r"([0-9a-fA-F]{1,16}):([0-9a-fA-F]{1,16}):([0-9]{1,20})\Z")

def lock_rows(raw,pid,identities):
    require(type(raw) is str and len(raw)<=1024*1024 and type(pid) is int and pid>1
            and type(identities) is list and len(identities)==2,"prova de locks inválida")
    want={(os.major(dev),os.minor(dev),ino) for dev,ino in identities}
    require(len(want)==2,"locks duplicados")
    seen=set()
    for line in raw.splitlines():
        fields=line.split()
        if len(fields)!=8 or not fields[0].removesuffix(":").isdigit():continue
        match=DEVICE.fullmatch(fields[5])
        if match is None:continue
        key=(int(match[1],16),int(match[2],16),int(match[3]))
        if key not in want:continue
        require(fields[1:4]==["FLOCK","ADVISORY","WRITE"] and fields[4]==str(pid)
                and fields[6:]==["0","EOF"] and key not in seen,"flock de SFTP divergente")
        seen.add(key)
    require(seen==want,"locks de manutenção/conta ausentes")
    return True

def file_ids(paths=LOCKS,*,uid=0):
    result=[]
    for path in paths:
        path=Path(path);parent=path.parent.lstat();info=path.lstat()
        require(path.resolve()==path and stat.S_ISDIR(parent.st_mode) and parent.st_uid==uid
                and (not parent.st_mode&0o022 or parent.st_mode&stat.S_ISVTX)
                and stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==0o600,"arquivo de lock inseguro")
        result.append((info.st_dev,info.st_ino))
    return result

def normalize_maintenance(fd,*,maintenance=MAINTENANCE,account=ACCOUNT,uid=0):
    """Tighten only the native legacy 0644 lock in place, under both FLOCKs.

    Historic installation opened this fixed lock with the default umask.
    Do not treat other permissions as proof, replace the inode, or release
    either lock. The strict daemon verification remains 0600.
    """
    path=Path(maintenance);parent=path.parent.lstat();info=path.lstat();opened=os.fstat(fd)
    require(path.resolve()==path and stat.S_ISDIR(parent.st_mode) and parent.st_uid==uid
            and (not parent.st_mode&0o022 or parent.st_mode&stat.S_ISVTX)
            and stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_nlink==1
            and stat.S_IMODE(info.st_mode) in (0o600,0o644)
            and (opened.st_dev,opened.st_ino,opened.st_uid,opened.st_mode,opened.st_nlink)
                ==(info.st_dev,info.st_ino,info.st_uid,info.st_mode,info.st_nlink),
            "trava de manutenção legada insegura")
    ids=[(info.st_dev,info.st_ino),*file_ids((account,),uid=uid)]
    lock_rows(Path("/proc/locks").read_text(),os.getpid(),ids)
    if stat.S_IMODE(info.st_mode)==0o644:
        os.fchmod(fd,0o600)
    require(file_ids((path,account),uid=uid)==ids
            and (os.fstat(fd).st_dev,os.fstat(fd).st_ino)==ids[0],
            "trava de manutenção mudou")
    lock_rows(Path("/proc/locks").read_text(),os.getpid(),ids)
    return True

def identity(pid,*,proc=Path("/proc"),boot=BOOT,unit=UNIT,uid=0):
    require(type(pid) is int and pid>1,"PID de origem inválido")
    path=proc/str(pid)
    require(process_uid(path)==(uid,)*4 and (path/"cgroup").read_text().splitlines()==["0::"+unit],
            "processo SFTP de origem não comprovado")
    return execution(boot.read_text().strip(),pid,process_start(path))

def prove(owner):
    """Production only: fixed systemd worker, fixed flock identities."""
    require(os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","root/systemd obrigatório")
    require(type(owner) is dict and set(owner)=={"boot","pid","start"} and identity(owner["pid"])==owner,
            "identidade do executor SFTP mudou")
    ids=file_ids()
    lock_rows(Path("/proc/locks").read_text(),owner["pid"],ids)
    require(identity(owner["pid"])==owner and file_ids()==ids,"locks mudaram durante a prova")
    return True
