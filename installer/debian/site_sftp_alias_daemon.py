"""Startup of the exact managed alias daemon in its own mount namespace.

No arbitrary arguments or paths. All source assets are generated anew, in a
root-private tmpfs mounted only within this already verified namespace.
The host administrative SSH and persistent canonical credential stay intact.
"""
import os,stat,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_hosting_transaction import require,create,directory
from site_sftp_private_namespace import namespace,propagation_private,mountinfo,inode,SOURCES
from site_sftp_mount import mount_record
from site_sftp_alias_runtime import material
from site_sftp_alias_assets import read_names
from site_sftp_plan import ROOT,KEYS,HOSTKEY
from site_sftp_alias_unit import COMMAND

UNIT="vps-control-sftp.service"
RUNDIR=Path("/run/vps-control-sftp")
VOLATILE=RUNDIR/".login-projection"
CONFIG=Path("/etc/vps-control-sftp/sshd_config")
PASSWORDS=CONFIG.parent/"passwords"
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}

def run(*args):
    return subprocess.run(args,check=True,timeout=15,capture_output=True,text=True,env=ENV).stdout

def scope():
    require(os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd"
            and Path("/proc/self/cgroup").read_text().strip()=="0::/system.slice/"+UNIT,
            "somente unidade SFTP gerenciada")
    require(run("/usr/bin/systemctl","show",UNIT,"-p","FragmentPath","--value").strip()=="/etc/systemd/system/"+UNIT
            and not run("/usr/bin/systemctl","show",UNIT,"-p","DropInPaths","--value").strip(),
            "unidade SFTP divergente")
    start=run("/usr/bin/systemctl","show",UNIT,"-p","ExecStart","--value").strip()
    from site_sftp_systemd import manager_start
    manager_start(start,os.getpid(),alias=True)
    require(run("/usr/bin/systemctl","show",UNIT,"-p","PrivateMounts","--value").strip()=="yes","namespace da unidade não habilitado")
    return namespace()

def isolated():
    current=scope()
    host=Path("/proc/1/mountinfo").read_bytes()
    require(scope()==current,"namespace mudou")
    run("/usr/bin/mount","--make-rprivate","/")
    require(scope()==current and Path("/proc/1/mountinfo").read_bytes()==host,"namespace PID 1 mudou")
    for line in mountinfo().splitlines():
        fields=line.split();require(len(fields)>=10 and "-" in fields,"mountinfo inválido")
        require(not any(x.startswith(("shared:","master:","propagate_from:")) for x in fields[6:fields.index("-")]),
                "propagação não isolada")
    return current

def tmpfs(current):
    directory(RUNDIR)
    require(RUNDIR.resolve()==RUNDIR and stat.S_IMODE(RUNDIR.lstat().st_mode)==0o755
            and any(line.split()[4]=="/run" and " - tmpfs " in line for line in mountinfo().splitlines()),"diretório de runtime inseguro")
    if not os.path.lexists(VOLATILE):VOLATILE.mkdir(mode=0o700)
    directory(VOLATILE,private=True)
    require(VOLATILE.resolve()==VOLATILE and VOLATILE.stat().st_gid==0 and
            stat.S_IMODE(VOLATILE.stat().st_mode)==0o700 and not any(VOLATILE.iterdir())
            and scope()==current and propagation_private(mountinfo(),VOLATILE)
            and mount_record(mountinfo(),VOLATILE) is None,"origem temporária SFTP insegura")
    run("/usr/bin/mount","-t","tmpfs","-o","rw,nosuid,nodev,noexec,noswap,mode=0700,size=1m","tmpfs",str(VOLATILE))
    data=mountinfo();record=mount_record(data,VOLATILE)
    require(scope()==current and record is not None and {"rw","nosuid","nodev","noexec"}<=record["options"]
            and any(line.split()[4]==str(VOLATILE) and " - tmpfs " in line and "noswap" in line.rsplit(" ",1)[-1].split(",") for line in data.splitlines())
            and mount_record(Path("/proc/1/mountinfo").read_text(),VOLATILE) is None,
            "tmpfs de credencial não privado")
    directory(VOLATILE,private=True)

def bind_material(current,files):
    expected=set(SOURCES)|({"passwords"} if PASSWORDS.exists() else set())
    require(type(files) is dict and set(files)==expected,"ativos da geração incompletos")
    tmpfs(current)
    paths={name:(Path(path),mode) for name,(path,mode) in SOURCES.items()}
    if "passwords" in files:paths["passwords"]=(PASSWORDS,0o600)
    # No secret in arguments, environment or output. Files are created
    # exclusively inside the tmpfs; host disk and host /run see no bytes.
    for name,(target,mode) in paths.items():
        body,requested=files[name];require(type(body) is bytes and requested==mode and 0<len(body)<=128*1024,"ativo de login inválido")
        source=VOLATILE/name;create(source,body,mode)
        require(source.resolve()==source and target.resolve()==target and scope()==current,"alvo de login divergente")
        exact=inode(source,mode);old=inode(target)
        data=mountinfo()
        require(propagation_private(data,target) and mount_record(data,target) is None,"alvo já montado")
        run("/usr/bin/mount","--bind",str(source),str(target))
        run("/usr/bin/mount","-o","remount,bind,ro,nodev,nosuid,noexec",str(target))
        data=mountinfo();record=mount_record(data,target)
        require(scope()==current and propagation_private(data,target) and record is not None
                and {"ro","nodev","nosuid","noexec"}<=record["options"]
                and inode(target,mode)==exact and inode(source,mode)==exact and old!=exact
                and mount_record(Path("/proc/1/mountinfo").read_text(),target) is None,
                "bind privado não comprovado")

def verify_effective(selected,external=None):
    run("/usr/sbin/sshd","-t","-f",str(CONFIG))
    names=read_names(selected["names"],selected["records"])
    listeners={"127.0.0.1:2222"} if external is None else set(external["proof"]["listen"])
    allow=set(item[3] for item in names.values()) if external is None else set(external["proof"]["allow_users"])
    for record in selected["records"]:
        slug,user=record["slug"],record["user"];login=names[slug][3];password=record["method"]=="password"
        sources=["127.0.0.1"] if external is None else [a.removesuffix("/32") for a in external["marker"]["marker"]["plan"]["endpoint"]["clients"]]+["127.0.0.1"]
        for source in sources:
            lines=set(run("/usr/sbin/sshd","-T","-f",str(CONFIG),"-C","user="+login+",host=localhost,addr="+source).splitlines())
            expected={"port 2222","permitrootlogin no","disableforwarding yes",
                      "permittty no","forcecommand internal-sftp -d /public -u 0022 -P symlink,hardlink",
                      "chrootdirectory "+ROOT+"/"+user,"authorizedkeysfile "+KEYS+"/"+user,
                      "passwordauthentication "+("yes" if password else "no"),
                      "pubkeyauthentication "+("no" if password else "yes"),
                      "authenticationmethods "+("password" if password else "publickey")}
            actual_listen={x.removeprefix("listenaddress ") for x in lines if x.startswith("listenaddress ")}
            actual_allow={v for x in lines if x.startswith("allowusers ") for v in x.removeprefix("allowusers ").split()}
            require(expected<=lines and actual_listen==listeners and actual_allow==allow,"política de login divergente")

def main():
    require(len(sys.argv)==1,"argumentos proibidos")
    current=isolated()
    files,selected=material()
    require(scope()==current,"namespace mudou durante geração")
    from site_sftp_external_daemon import prepare,recheck
    files,external=prepare(files,selected)
    bind_material(current,files)
    verify_effective(selected,external)
    require(recheck(external,selected),"lease de partida não comprovado")
    from site_sftp_alias_receipt import publish
    require(publish(selected) is True,"recibo de geração não comprovado")
    if external is not None:
        from site_sftp_external_receipt import publish as publish_external
        require(publish_external(selected,external),"recibo externo não comprovado")
    require(scope()==current and recheck(external,selected),"namespace ou lease mudou antes do listener")
    os.execv("/usr/sbin/sshd",["/usr/sbin/sshd","-D","-e","-f",str(CONFIG)])

if __name__=="__main__":main()
