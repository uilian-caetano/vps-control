"""Root-only reader for a bounded boot-ephemeral SFTP marker. No writes."""
import json,os,stat,subprocess,time,hashlib
from pathlib import Path
from site_sftp_external_guard_probe import prove,LIVE_TABLE
from site_sftp_external_lease import active_marker,validate_plan
from site_sftp_external_transaction import require
from site_sftp_alias_startup import UUID

ROOT=Path("/run/vps-control-sftp-external")
NAME="lease.json"
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}

def unique(pairs):
    out={}
    for key,value in pairs:
        require(key not in out,"chave de marcador duplicada")
        out[key]=value
    return out

def root_directory(fd):
    info=os.fstat(fd)
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==info.st_gid==0
            and stat.S_IMODE(info.st_mode)==0o700,"diretório de lease inseguro")

def read_at(directory_fd):
    root_directory(directory_fd)
    fd=os.open(NAME,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory_fd)
    with os.fdopen(fd,"rb") as stream:
        st=os.fstat(stream.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_uid==st.st_gid==0 and st.st_nlink==1
                and stat.S_IMODE(st.st_mode)==0o600 and 0<st.st_size<=65536,"marcador de lease inseguro")
        data=stream.read(65537)
        after=os.fstat(stream.fileno())
        named=os.stat(NAME,dir_fd=directory_fd,follow_symlinks=False)
        def identity(s):return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        require(len(data)==st.st_size and identity(st)==identity(after)==identity(named),"marcador de lease mudou")
    row=json.loads(data.decode("ascii"),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("JSON inválido")))
    require(type(row) is dict and set(row)=={"marker","grants"} and type(row["grants"]) is dict,"envelope de lease inválido")
    return row

def read():
    require(os.geteuid()==0 and Path("/run").resolve()==Path("/run"),"runtime root obrigatório")
    try:fd=os.open(ROOT,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    except FileNotFoundError:return None
    try:
        root_directory(fd)
        # Existing directory without a marker is uncertain, never silently
        # equivalent to a normal local startup. Coordinator must clean it.
        value=read_at(fd)
        actual=ROOT.lstat();opened=os.fstat(fd)
        require((actual.st_dev,actual.st_ino)==(opened.st_dev,opened.st_ino),"diretório de lease mudou")
        return value
    finally:os.close(fd)

def boot_digest():
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    require(UUID.fullmatch(boot),"boot inválido")
    return hashlib.sha256(boot.encode("ascii")).hexdigest()

def now_ns():return time.clock_gettime_ns(time.CLOCK_BOOTTIME)

def live_guard(plan):
    validate_plan(plan)
    raw=subprocess.run(["/usr/sbin/nft","-j","-n","list","table","inet",LIVE_TABLE],check=True,timeout=5,capture_output=True,text=True,env=ENV).stdout
    require(len(raw)<=128*1024,"guard excede limite")
    return prove(raw,plan["endpoint"],timeout=plan["seconds"],table_name=LIVE_TABLE)

def verify_envelope(value,*,plan):
    require(type(value) is dict and set(value)=={"marker","grants"},"envelope inválido")
    first=live_guard(plan)
    active_marker(value["marker"],plan=plan,guard=first,boot=boot_digest(),now_ns=now_ns())
    require(read()==value and live_guard(plan)==first,"lease mudou durante prova")
    return first
