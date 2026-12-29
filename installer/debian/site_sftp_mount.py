"""Verified bind mount boundary for one SFTP-only public directory.

No daemon, account, credentials or real site provisioning. Caller holds
maintenance/account locks and a private lifecycle journal before mutation.
"""
import os,stat,subprocess
from pathlib import Path,PurePosixPath
from site_specs import SiteSpec
from site_removal_quarantine import no_nested_mounts,decode_mount_path,expected_directory
from site_hosting_transaction import directory,require,sync_directory
from site_sftp_plan import ROOT


def mount_record(mountinfo,target):
    target=PurePosixPath(str(target));found=[]
    require(target.is_absolute() and ".." not in target.parts,"mount invalido")
    for line in mountinfo.splitlines():
        fields=line.split();require(len(fields)>=10 and "-" in fields,"mountinfo invalido")
        if PurePosixPath(decode_mount_path(fields[4]))==target:
            require(fields[0].isdigit() and len(fields[2].split(":"))==2,"mount id invalido")
            found.append({"id":int(fields[0]),"device":fields[2],"root":decode_mount_path(fields[3]),"options":set(fields[5].split(","))})
    require(len(found)<=1,"mount sobreposto")
    return found[0] if found else None


def verify_mount(source,target,mountinfo):
    record=mount_record(mountinfo,target)
    require(record is not None and {"rw","nodev","nosuid","noexec"}<=record["options"],"flags SFTP divergentes")
    a=source.lstat();b=target.lstat()
    require(stat.S_ISDIR(a.st_mode) and stat.S_ISDIR(b.st_mode) and (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"bind nao corresponde ao public")
    return {"mount_id":record["id"],"device":record["device"],"inode":a.st_ino,"st_dev":a.st_dev}


def root_dir(path):
    info=path.lstat();require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==0 and stat.S_IMODE(info.st_mode)==0o755,"chroot inseguro")


def root_create(path,*,exist_ok=False):
    try:path.mkdir(mode=0o755)
    except FileExistsError:
        if not exist_ok:raise
    else:os.chown(path,0,0);path.chmod(0o755)
    root_dir(path)


def mountinfo():
    """Observe the mount namespace managed by the actual systemd PID 1.

    ProtectSystem/ReadWritePaths can project the same host bind twice inside
    the worker namespace. Use PID 1's read-only mountinfo to prove exactly
    one real bind and keep the independent current-path inode plus host flags check.
    No namespace entry or sandbox permissions are changed.
    """
    if Path("/proc/1/comm").read_text().strip()=="systemd":
        return Path("/proc/1/mountinfo").read_text(encoding="utf-8")
    return Path("/proc/self/mountinfo").read_text(encoding="utf-8")


def run(*args):return subprocess.run(args,check=True,timeout=15,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def bind(site,uid,gid,*,root=Path(ROOT)):
    require(os.geteuid()==0 and isinstance(site,SiteSpec),"root/site obrigatorio")
    source=Path(site.root);expected_directory(source,uid,gid)
    require(source.resolve()==source,"public nao canonico")
    no_nested_mounts(source,mountinfo())
    root=Path(root);directory(root.parent);root_create(root,exist_ok=True)
    require(root.resolve()==root,"chroot nao canonico")
    chroot=root/site.user;root_create(chroot)
    target=chroot/"public";root_create(target)
    require(mount_record(mountinfo(),target) is None,"mount existente")
    mounted=False
    try:
        run("/usr/bin/mount","--bind",str(source),str(target));mounted=True
        run("/usr/bin/mount","-o","remount,bind,rw,nosuid,nodev,noexec",str(target))
        return verify_mount(source,target,mountinfo())
    except BaseException:
        if mounted:
            a=source.lstat();b=target.lstat()
            require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino) and mount_record(mountinfo(),target) is not None,"mount incerto; revisao")
            run("/usr/bin/umount",str(target))
        require(mount_record(mountinfo(),target) is None,"rollback mount incompleto")
        root_dir(target);target.rmdir();chroot.rmdir();sync_directory(root)
        raise


def unbind(site,expected,*,root=Path(ROOT)):
    require(os.geteuid()==0 and isinstance(site,SiteSpec),"root/site obrigatorio")
    root=Path(root);root_dir(root);chroot=root/site.user;root_dir(chroot);target=chroot/"public";source=Path(site.root)
    require(verify_mount(source,target,mountinfo())==expected,"identidade mount mudou")
    # No lazy/forced unmount: active sessions must disconnect first.
    run("/usr/bin/umount",str(target));require(mount_record(mountinfo(),target) is None,"desmontagem inconclusiva")
    root_dir(target);target.rmdir();chroot.rmdir();sync_directory(root)
