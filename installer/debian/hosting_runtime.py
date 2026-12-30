"""Prepare a masked Debian 13 PHP-FPM runtime for isolated hosting.

Explicit root-only maintenance, separate from panel PHP and from DNS. A stock
www pool is removed from the active configuration only after saving its exact
contents. The idle pool has a root-only socket and no shared web endpoint.
"""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_hosting_transaction import create, journal, sync_directory

STATE=Path("/var/lib/vps-control-hosting-runtime")
POOLS=Path("/etc/php/8.4/fpm/pool.d")
PUBLIC=Path("/etc/vps-control-panel/public-hosting.json")
UNIT="php8.4-fpm.service"
MASK=Path("/etc/systemd/system")/UNIT
IDLE_NAME="vps-control-idle.conf"
IDLE=b"""[vps-control-idle]
user = nobody
group = nogroup
listen = /run/php/vps-control-hosting-idle.sock
listen.owner = root
listen.group = root
listen.mode = 0600
pm = ondemand
pm.max_children = 1
pm.process_idle_timeout = 10s
clear_env = yes
security.limit_extensions = .php
"""
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}


def require(ok,message):
    if not ok:
        raise RuntimeError(message)


def run(*args,check=True):
    return subprocess.run(args,text=True,capture_output=True,timeout=30,check=check,env=ENV)


def ctl(*args,check=True):
    return run("/usr/bin/systemctl",*args,check=check)


def secure_directory(path,private=False):
    info=path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode & 0o022
            and (not private or stat.S_IMODE(info.st_mode)==0o700),"unsafe runtime directory")


def secure_file(path):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and not info.st_mode & 0o022 and info.st_size<=1024*1024,"unsafe runtime file")
    return path.read_bytes()


class CapacityError(RuntimeError):
    """Insufficient verified memory headroom, before any configuration write."""


def mixed_capacity(available_kib,workers,python_limits,*,optional_mib=0):
    """Charge all verified configured PHP and Python concurrency, no swap.

    Python limits represent the full MemoryMax of each registered app, not
    RSS or the number of domain aliases. Callers must independently verify
    the live inventory before using this pure admission calculation.
    """
    require(type(available_kib) is int and available_kib>=0
            and type(workers) is int and 0<=workers<=200
            and isinstance(python_limits,(list,tuple)) and len(python_limits)<=100
            and all(type(n) is int and 96<=n<=4096 for n in python_limits)
            and type(optional_mib) is int and 0<=optional_mib<=6750,"invalid capacity")
    if available_kib < (320+64*workers+sum(python_limits)+optional_mib)*1024:
        raise CapacityError("insufficient memory headroom")


def worker_capacity(available_kib,workers):
    # Legacy PHP-only callers retain the exact former threshold.
    mixed_capacity(available_kib,workers,())


def capacity(available_kib,pools):
    require(type(pools) is int and 0<=pools<=100,"invalid capacity")
    worker_capacity(available_kib,2*pools)


def admission_profile(available_kib,existing_workers,*,prefer_light=False,python_limits=(),optional_mib=0):
    """Pure recommendation; never changes existing pools or admits on swap.

    The caller must count independently verified, configured worker maxima,
    not just currently running workers. Lite allows one concurrent PHP
    request for a new site; existing configurations are never rewritten.
    """
    require(type(existing_workers) is int and 0<=existing_workers<=198
            and type(prefer_light) is bool,"invalid worker inventory")
    for workers in ((1,) if prefer_light else (2,1)):
        try:mixed_capacity(available_kib,existing_workers+workers,python_limits,optional_mib=optional_mib)
        except CapacityError:continue
        return workers
    raise CapacityError("insufficient memory headroom")


def memory_value(key):
    require(key in {"MemTotal","MemAvailable"},"invalid memory field")
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith(key+":"):
            return int(line.split()[1])
    raise RuntimeError("memory data unavailable")


def available_memory():return memory_value("MemAvailable")


def total_memory():return memory_value("MemTotal")


def approved_config(addresses):
    require(isinstance(addresses,list) and 1<=len(addresses)<=4,"IP approval required")
    values=[ipaddress.ip_address(p) for p in addresses]
    require(all(v.is_global for v in values) and len(set(values))==len(values),"invalid approved IP")
    return (json.dumps({"approved_ips":sorted(str(v) for v in values)},sort_keys=True)+"\n").encode()


def stock_pool(path):
    stock=secure_file(path)
    require(stat.S_IMODE(path.lstat().st_mode)==0o644,"unexpected stock pool mode")
    lines=run("/usr/bin/dpkg-query","-W","-f=${Conffiles}","php8.4-fpm").stdout.splitlines()
    records=[l.split() for l in lines if l.split() and l.split()[0]==str(path)]
    require(len(records)==1 and len(records[0])==2
            and hashlib.md5(stock,usedforsecurity=False).hexdigest()==records[0][1],
            "stock pool differs from package; review required")
    return stock


def health():
    for service in ("nginx.service","vps-control-panel-fpm.service","vps-control-panel-web.service"):
        ctl("is-active","--quiet",service)


def masked():
    return MASK.is_symlink() and os.readlink(MASK)=="/dev/null" and MASK.lstat().st_uid==0


def runtime_status():
    return ctl("is-active",UNIT,check=False).stdout.strip()


def assert_initial():
    for p in (POOLS,PUBLIC.parent,STATE.parent,MASK.parent):
        secure_directory(p)
    require(masked() and runtime_status()=="inactive","expected masked, inactive FPM")
    require(set(POOLS.glob("*.conf"))=={POOLS/"www.conf"},"existing pool configuration requires review")
    require(not os.path.lexists(PUBLIC),"approved IP config already exists")
    health()
    capacity(available_memory(),1)


def prepare(addresses):
    assert_initial()
    ip_bytes=approved_config(addresses)
    stock=stock_pool(POOLS/"www.conf")
    if not os.path.lexists(STATE):
        STATE.mkdir(mode=0o700)
    secure_directory(STATE,private=True)
    record_path=STATE/"runtime.json"
    backup=STATE/"www.conf"
    if record_path.exists():
        previous=json.loads(secure_file(record_path))
        require(previous.get("status")=="rolled_back" and secure_file(backup)==stock,
                "prior runtime operation requires review")
    else:
        create(backup,stock,0o600)
    record={"status":"preparing","stock":hashlib.sha256(stock).hexdigest(),
            "approved_ips":addresses}
    journal(record_path,record,initial=not record_path.exists())
    try:
        require(secure_file(POOLS/"www.conf")==stock,"stock pool drift")
        (POOLS/"www.conf").unlink()
        sync_directory(POOLS)
        create(POOLS/IDLE_NAME,IDLE,0o644)
        create(PUBLIC,ip_bytes,0o644)
        sync_directory(POOLS)
        sync_directory(PUBLIC.parent)
        run("/usr/sbin/php-fpm8.4","-t")
        capacity(available_memory(),1)
        require(masked(),"FPM mask changed")
        ctl("unmask",UNIT)
        ctl("enable","--now",UNIT)
        ctl("is-active","--quiet",UNIT)
        ctl("is-enabled","--quiet",UNIT)
        health()
        record["status"]="active"
        journal(record_path,record)
    except BaseException:
        restore()
        raise
    print("OK isolated FPM runtime active; DNS and panel preserved.")


def restore():
    secure_directory(STATE,private=True)
    secure_directory(POOLS)
    secure_directory(PUBLIC.parent)
    record_path=STATE/"runtime.json"
    record=json.loads(secure_file(record_path))
    require(record.get("status") in ("preparing","active","review"),"runtime rollback not available")
    stock=secure_file(STATE/"www.conf")
    require(hashlib.sha256(stock).hexdigest()==record["stock"],"stock backup changed")
    ip_bytes=approved_config(record["approved_ips"])
    stock_path=POOLS/"www.conf"
    idle=POOLS/IDLE_NAME
    require(set(POOLS.glob("*.conf"))<={stock_path,idle},"hosting pools exist; preserve live sites")
    for path,data in ((stock_path,stock),(idle,IDLE),(PUBLIC,ip_bytes)):
        if os.path.lexists(path):
            require(secure_file(path)==data,"runtime file modified; review required")
    require(masked() or not os.path.lexists(MASK),"systemd unit changed")
    try:
        if not masked():
            ctl("disable","--now",UNIT)
            ctl("mask",UNIT)
        require(masked() and runtime_status()=="inactive","FPM not restored to masked state")
        if idle.exists():
            idle.unlink()
        if PUBLIC.exists():
            PUBLIC.unlink()
        if not stock_path.exists():
            create(stock_path,stock,0o644)
        sync_directory(POOLS)
        sync_directory(PUBLIC.parent)
        run("/usr/sbin/php-fpm8.4","-t")
        health()
        record["status"]="rolled_back"
        journal(record_path,record)
    except BaseException:
        record["status"]="review"
        journal(record_path,record)
        raise
    print("OK previous FPM mask and stock config restored.")


def main():
    import fcntl
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("prepare","restore"))
    parser.add_argument("--approved-ip",action="append",default=[])
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    require(os.geteuid()==0 and args.confirm and Path("/proc/1/comm").read_text().strip()=="systemd",
            "requires root, systemd and confirmation")
    require(args.action=="prepare" or not args.approved_ip,"unexpected IP argument")
    fd=os.open("/run/lock/vps-control-panel-dev.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and not info.st_mode & 0o022,"unsafe maintenance lock")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.action=="prepare":
            prepare(args.approved_ip)
        else:
            restore()
    finally:
        os.close(fd)


if __name__=="__main__":
    try:
        main()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
        sys.exit("FALHA: "+str(exc))
