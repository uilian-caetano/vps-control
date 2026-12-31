"""Mount proof for the dedicated short-name SFTP namespace.

The mutation entry point is deliberately restricted to the disposable
systemd test, not installed or wired as a real service. No arbitrary paths
or commands are accepted. A future service must prove startup material,
cgroup, identity, journal and release before using the same boundary.
"""
import os,stat,subprocess,sys
from pathlib import Path,PurePosixPath
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_hosting_transaction import require,directory
from site_removal_quarantine import decode_mount_path
from site_sftp_mount import mount_record

SOURCES={
    "passwd":("/etc/passwd",0o644),
    "group":("/etc/group",0o644),
    "shadow":("/etc/shadow",0o600),
    "gshadow":("/etc/gshadow",0o600),
    "nsswitch.conf":("/etc/nsswitch.conf",0o644),
    "sshd_config":("/etc/vps-control-sftp/sshd_config",0o600),
}
FIXTURE=Path("/opt/cdns-sftp-name-fixture")
UNIT="cdns-sftp-name-fixture.service"
VOLATILE=Path("/run/cdns-sftp-name-fixture")

def propagation_private(data,target):
    target=PurePosixPath(target)
    require(target.is_absolute() and ".." not in target.parts,"alvo de identidade inválido")
    roots=[]
    for line in data.splitlines():
        fields=line.split();require(len(fields)>=10 and "-" in fields,"mountinfo inválido")
        point=PurePosixPath(decode_mount_path(fields[4]));end=fields.index("-")
        require(end>=6,"mountinfo inválido")
        if point==target or point in target.parents:
            roots.append(point)
            require(not any(x.startswith("shared:") for x in fields[6:end]),"propagação compartilhada não permitida")
    require(PurePosixPath("/") in roots,"raiz de mountinfo ausente")
    return True

def namespace():
    a=os.stat("/proc/self/ns/mnt");b=os.stat("/proc/1/ns/mnt")
    require((a.st_dev,a.st_ino)!=(b.st_dev,b.st_ino),"namespace de montagem do host recusado")
    return (a.st_dev,a.st_ino)

def fixture_scope():
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0 and Path("/.dockerenv").is_file()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"}
            and Path("/proc/self/cgroup").read_text().strip()=="0::/system.slice/"+UNIT,
            "somente daemon sintético isolado")
    return namespace()

def mountinfo():return Path("/proc/self/mountinfo").read_text()

def inode(path,mode=None):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022 and info.st_nlink==1
            and (mode is None or stat.S_IMODE(info.st_mode)==mode),"arquivo de identidade inseguro")
    return (info.st_dev,info.st_ino,info.st_size)

def isolate_fixture():
    # PrivateMounts creates a distinct namespace but systemd can still
    # make it a shared peer group (with upstream slave relationships).
    # Detach propagation recursively *inside the already proven namespace*.
    scope=fixture_scope()
    host=Path("/proc/1/mountinfo").read_bytes()
    require(fixture_scope()==scope,"namespace mudou antes de isolar")
    subprocess.run(["/usr/bin/mount","--make-rprivate","/"],check=True,timeout=10,capture_output=True)
    require(fixture_scope()==scope and Path("/proc/1/mountinfo").read_bytes()==host,
            "namespace de PID 1 mudou")
    for line in mountinfo().splitlines():
        fields=line.split();require(len(fields)>=10 and "-" in fields,"mountinfo inválido")
        require(not any(x.startswith(("shared:","master:","propagate_from:")) for x in fields[6:fields.index("-")]),
                "propagação da fixture não isolada")
    print("OK recursive private propagation inside fixture namespace; PID 1 unchanged.",flush=True)
    return scope

def bind_fixture():
    scope=isolate_fixture();directory(FIXTURE,private=True)
    require(FIXTURE.resolve()==FIXTURE,"diretório de identidade inválido")
    directory(VOLATILE,private=True);require(VOLATILE.resolve()==VOLATILE,"diretório volátil divergente")
    require(any(line.split()[4]=="/run" and " - tmpfs " in line for line in mountinfo().splitlines()),"credencial volátil fora de tmpfs")
    paths=[(FIXTURE/name,Path(path),mode) for name,(path,mode) in SOURCES.items()]
    pw=VOLATILE/"passwords";disk=Path("/etc/vps-control-sftp/passwords")
    require(os.path.lexists(pw)==os.path.lexists(disk),"projeção de senha incompleta")
    if os.path.lexists(pw):paths.append((pw,disk,0o600))
    for source,target,mode in paths:
        path=str(target)
        require(source.resolve()==source and target.resolve()==target,"identidade fora dos caminhos canônicos")
        expected=inode(source,mode);original=inode(target)
        data=mountinfo()
        require(fixture_scope()==scope and propagation_private(data,target) and mount_record(data,target) is None,
                "alvo de identidade já projetado ou namespace divergente")
        # Before any bind, prove that neither the ancestor mount nor the
        # target participates in shared propagation. Source and target are
        # fixed and root-private; never call against a non-disposable host.
        subprocess.run(["/usr/bin/mount","--bind",str(source),path],check=True,timeout=10,capture_output=True)
        subprocess.run(["/usr/bin/mount","-o","remount,bind,ro,nodev,nosuid,noexec",path],check=True,timeout=10,capture_output=True)
        data=mountinfo();record=mount_record(data,target)
        require(fixture_scope()==scope and propagation_private(data,target) and record is not None
                and {"ro","nodev","nosuid","noexec"}<=record["options"] and inode(target,mode)==expected
                and inode(source,mode)==expected and original!=expected,"bind de identidade não comprovado")
    return True

def main():
    require(bind_fixture() is True,"projeção não comprovada")
    # No shell, free arguments or externally accessible listener. The
    # fixture-generated canonical absolute config has port 2227 loopback.
    config=Path("/etc/vps-control-sftp/sshd_config")
    inode(config,0o600)
    subprocess.run(["/usr/sbin/sshd","-t","-f",str(config)],check=True,timeout=10,capture_output=True)
    effective=subprocess.run(["/usr/sbin/sshd","-T","-f",str(config)],check=True,timeout=10,capture_output=True,text=True).stdout.splitlines()
    require([line for line in effective if line.startswith("listenaddress ")]==["listenaddress 127.0.0.1:2227"] and [line for line in effective if line.startswith("port ")]==["port 2227"],"listener sintético divergente")
    print("OK private mount namespace and immutable bound identity files.",flush=True)
    os.execv("/usr/sbin/sshd",["/usr/sbin/sshd","-D","-e","-f",str(config)])

if __name__=="__main__":main()
