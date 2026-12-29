"""Move one verified site tree into private quarantine, never follow its files.

This helper does not stop services, delete DNS, change the inventory or remove
accounts. A caller must hold the appropriate maintenance/account locks and
verify the site has no active runtime or mounts before invoking it.
"""
import os
from pathlib import Path,PurePosixPath
import re
import stat
from site_publication_plan import PublicationTarget
from site_hosting_transaction import directory,require,sync_directory

SITES=Path("/srv/vps-control/sites")
QUARANTINE=Path("/srv/vps-control/quarantine")
JOB=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
ESCAPES={"040":" ","011":"\t","012":"\n","134":"\\"}


def decode_mount_path(value):
    if not isinstance(value,str) or not value.startswith("/"):raise ValueError("mount path invalido")
    def replace(match):
        code=match.group(1)
        if code not in ESCAPES:raise ValueError("escape de mount invalido")
        return ESCAPES[code]
    return re.sub(r"\\([0-7]{3})",replace,value)


def no_nested_mounts(source,mountinfo):
    """Refuse bind mounts and mountpoints at or below the exact site tree."""
    source=PurePosixPath(str(source))
    require(source.is_absolute() and ".." not in source.parts,"raiz de site invalida")
    for line in mountinfo.splitlines():
        fields=line.split()
        require(len(fields)>=10 and "-" in fields,"inventario de mounts invalido")
        point=PurePosixPath(decode_mount_path(fields[4]))
        require(point!=source and source not in point.parents,"mount no site; desmontagem verificada obrigatoria")


def expected_directory(path,uid,gid):
    info=path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid and info.st_gid==gid
            and stat.S_IMODE(info.st_mode)==0o750,"diretorio de site divergente")
    return info


def quarantine(target,uid,gid,job,*,sites=SITES,root=QUARANTINE,mountinfo=None):
    require(os.name=="posix" and os.geteuid()==0,"requer root")
    require(isinstance(target,PublicationTarget) and type(uid) is int and uid>0 and type(gid) is int and gid>0
            and isinstance(job,str) and JOB.fullmatch(job),"identidade de quarentena invalida")
    sites=Path(sites);root=Path(root)
    directory(sites);directory(root.parent)
    require(sites.is_absolute() and root.is_absolute() and sites!=root and root not in sites.parents and sites not in root.parents,
            "destino de quarentena invalido")
    source=sites/target.site.slug;before=expected_directory(source,uid,gid)
    expected_directory(source/"public",uid,gid)
    require(source.resolve()==source,"raiz de site nao canonica")
    if mountinfo is None:mountinfo=Path("/proc/self/mountinfo").read_text(encoding="utf-8")
    no_nested_mounts(source,mountinfo)
    root.mkdir(mode=0o700,exist_ok=True);directory(root,private=True)
    require(root.resolve()==root and root.stat().st_dev==before.st_dev,"quarentena deve usar o mesmo filesystem")
    container=root/(target.site.slug+"."+job);container.mkdir(mode=0o700);directory(container,private=True)
    destination=container/"site"
    require(not os.path.lexists(destination),"quarentena ocupada")
    current=expected_directory(source,uid,gid)
    require((current.st_dev,current.st_ino)==(before.st_dev,before.st_ino),"site alterado antes da movimentacao")
    os.rename(source,destination)
    moved=expected_directory(destination,uid,gid)
    require((moved.st_dev,moved.st_ino)==(before.st_dev,before.st_ino) and not os.path.lexists(source),"movimentacao inconclusiva")
    sync_directory(container);sync_directory(root);sync_directory(sites)
    return {"destination":str(destination),"uid":uid,"gid":gid,"device":moved.st_dev,"inode":moved.st_ino,"fingerprint":target.fingerprint}
