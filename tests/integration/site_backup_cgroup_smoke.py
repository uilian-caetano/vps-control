"""Disposable systemd worker proof, synthetic content only; never runs on VPS.

The unit is deliberately not part of the release installer. Proves private
noswap tmpfs + cgroup limits and live child accounting, not site backup itself.
"""
import errno,fcntl,os,pwd,select,stat,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,"/opt/vps-control-panel/installer/debian")
from site_backup_cgroup import UNIT,ROOT,MEM,prove,admit,stage_mount,shmem_bytes,read_small,check_children,stage_identity
from site_hosting_transaction import require

STAGE=Path("/run/vps-control-site-backup")
CG=ROOT/UNIT.lstrip("/")
# Use noncompressible data to exercise actual allocated pages, no user files.
N=4*MEM
CHILD='''import fcntl,os,sys
fd=os.memfd_create("synthetic-cdns",os.MFD_ALLOW_SEALING)
with os.fdopen(os.dup(fd),"wb",buffering=0) as out:out.write(os.urandom(4*1024*1024))
fcntl.fcntl(fd,fcntl.F_ADD_SEALS,fcntl.F_SEAL_SEAL|fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_WRITE)
with open("/run/vps-control-site-backup/synthetic/data","xb") as out:out.write(os.urandom(4*1024*1024))
print("ready",flush=True)
assert sys.stdin.readline()=="exit\\n"
os.close(fd)
os.unlink("/run/vps-control-site-backup/synthetic/data")
'''
def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable systemd required")
    proof=prove();admit(N,2*N,proof)
    identity=stage_identity()
    st=STAGE.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and stat.S_IMODE(st.st_mode)==0o711
            and not any(STAGE.iterdir()),"private stage divergence")
    # Attempt opening controller for writes; don't write even a byte.
    try:fd=os.open(CG/"memory.swap.max",os.O_WRONLY|os.O_NOFOLLOW)
    except OSError as exc:require(exc.errno in (errno.EROFS,errno.EACCES,errno.EPERM),"unexpected cgroup refusal")
    else:
        os.close(fd);raise RuntimeError("controller writable")
    before=shmem_bytes(read_small(CG/"memory.stat",16384))
    account=pwd.getpwnam("vps-control-agent")
    folder=STAGE/"synthetic";folder.mkdir(mode=0o700)
    os.chown(folder,account.pw_uid,account.pw_gid)
    child=subprocess.Popen([sys.executable,"-I","-B","-c",CHILD],
        user=account.pw_uid,group=account.pw_gid,extra_groups=[],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        require(select.select([child.stdout],[],[],10)[0] and child.stdout.readline()==b"ready\n","synthetic child not ready")
        live=check_children({child.pid:account.pw_uid})
        require(live["maximum"]==proof["maximum"],"memory limit changed")
        deadline=time.monotonic()+5
        while True:
            check_children({child.pid:account.pw_uid})
            after=shmem_bytes(read_small(CG/"memory.stat",16384))
            if after-before>=2*N:break
            require(time.monotonic()<deadline,"tmpfs/memfd shmem charge not proven")
            time.sleep(.1)
        require(stage_identity(empty=False)==identity,"private tmpfs identity changed")
        require((folder/"data").stat().st_size==N,"synthetic stage missing")
        child.stdin.write(b"exit\n");child.stdin.flush()
        require(child.wait(timeout=10)==0,"synthetic child failed")
        require(not any(folder.iterdir()),"synthetic stage remains")
        folder.rmdir();prove();require(stage_identity()==identity,"private tmpfs changed")
    finally:
        if child.poll() is None:child.kill();child.wait(timeout=5)
    swaps=read_small(Path("/proc/swaps"),16384).splitlines()
    print("OK exact dedicated cgroup, zero swap/zswap, ro controllers, private noswap tmpfs, UID child membership and >=8MiB shmem charged.",flush=True)
    print("Host swap active:",len(swaps)>1,flush=True)
if __name__=="__main__":main()
