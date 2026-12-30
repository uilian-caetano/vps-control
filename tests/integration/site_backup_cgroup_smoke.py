"""Disposable systemd worker proof, synthetic content only; never runs on VPS.

The unit is deliberately not part of the release installer. Proves private
noswap tmpfs + cgroup limits and live child accounting, not site backup itself.
"""
import errno,fcntl,os,pwd,select,stat,sys,time
from pathlib import Path
sys.path.insert(0,"/opt/vps-control-panel/installer/debian")
from site_backup_cgroup import UNIT,ROOT,MEM,prove,admit,stage_mount,shmem_bytes,read_small,check_children,stage_identity
from site_hosting_transaction import require

STAGE=Path("/run/vps-control-site-backup")
CG=ROOT/UNIT.lstrip("/")
# Use noncompressible data to exercise actual allocated pages, no user files.
N=4*MEM
CHILD='''import fcntl,os,sys
assert os.getuid()==os.geteuid()==int(sys.argv[1]) and os.getgid()==os.getegid()==int(sys.argv[2]) and not os.getgroups()
status=dict(line.split(':',1) for line in open('/proc/self/status') if ':' in line)
assert int(status['CapEff'],16)==0 and status['NoNewPrivs'].strip()=='1'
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
    # Narrow capabilities are exact, not merely present in bounding set.
    # No explicit User= directive: systemd system-service defaults root,
    # independently proven at runtime. Preserve NoNewPrivileges.
    status=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    caps={k:int(status[k],16) for k in ("CapEff","CapPrm","CapBnd","CapInh","CapAmb")}
    print("Fixture capability proof:",{k:hex(v) for k,v in caps.items()},"NNP",status["NoNewPrivs"].strip(),flush=True)
    require(os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0) and status["NoNewPrivs"].strip()=="1"
            and all(caps[k]==0xc3 for k in ("CapEff","CapPrm","CapBnd"))
            and caps["CapInh"]==caps["CapAmb"]==0,"coordinator identity/caps diverged")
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
    # Synthetic single-threaded fixture only: use an explicit ordinary fork,
    # fixed identity transition and exec. Report the precise failed stage
    # instead of subprocess's ambiguous EPERM. No sandbox flags/caps relaxed.
    command=[sys.executable,"-I","-B","-c",CHILD,str(account.pw_uid),str(account.pw_gid)]
    gate_r,gate_w=os.pipe2(os.O_CLOEXEC)
    ready_r,ready_w=os.pipe2(os.O_CLOEXEC)
    child=os.fork()
    if child==0:
        step="pipes"
        try:
            os.close(gate_w);os.close(ready_r)
            os.dup2(gate_r,0);os.dup2(ready_w,1)
            os.close(gate_r);os.close(ready_w)
            step="setgroups";os.setgroups([])
            step="setgid";os.setgid(account.pw_gid)
            step="setuid";os.setuid(account.pw_uid)
            step="exec";os.execve(command[0],command,{"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8"})
        except OSError as exc:
            os.write(2,("fixture transition "+step+" errno "+str(exc.errno)+"\n").encode("ascii"))
        finally:os._exit(126)
    os.close(gate_r);os.close(ready_w)
    reaped=False
    try:
        require(select.select([ready_r],[],[],10)[0] and os.read(ready_r,6)==b"ready\n","synthetic child not ready")
        live=check_children({child:account.pw_uid})
        require(live["maximum"]==proof["maximum"],"memory limit changed")
        deadline=time.monotonic()+5
        while True:
            check_children({child:account.pw_uid})
            after=shmem_bytes(read_small(CG/"memory.stat",16384))
            if after-before>=2*N:break
            require(time.monotonic()<deadline,"tmpfs/memfd shmem charge not proven")
            time.sleep(.1)
        require(stage_identity(empty=False)==identity,"private tmpfs identity changed")
        require((folder/"data").stat().st_size==N,"synthetic stage missing")
        require(os.write(gate_w,b"exit\n")==5,"fixture gate failed")
        deadline=time.monotonic()+10
        while True:
            pid,status=os.waitpid(child,os.WNOHANG)
            if pid:
                reaped=True;require(os.waitstatus_to_exitcode(status)==0,"synthetic child failed");break
            require(time.monotonic()<deadline,"synthetic child timeout")
            time.sleep(.05)
        require(not any(folder.iterdir()),"synthetic stage remains")
        folder.rmdir();prove();require(stage_identity()==identity,"private tmpfs changed")
    finally:
        os.close(gate_w);os.close(ready_r)
        if not reaped:
            # Closing the gate makes a healthy child exit. The service
            # manager owns the control-group-wide timeout; do not add CAP_KILL.
            deadline=time.monotonic()+2
            while time.monotonic()<deadline:
                pid,_=os.waitpid(child,os.WNOHANG)
                if pid:break
                time.sleep(.05)
    swaps=read_small(Path("/proc/swaps"),16384).splitlines()
    print("OK exact dedicated cgroup, zero swap/zswap, ro controllers, private noswap tmpfs, UID child membership and >=8MiB shmem charged.",flush=True)
    print("Host swap active:",len(swaps)>1,flush=True)
if __name__=="__main__":main()
