"""Promote verified candidate metadata before swapping inactive scopes.
Caller holds exclusive site maintenance and verified root-private candidate.
No file contents read, no changes to original tree, and no publication.
"""
import os,stat
from site_backup_manifest import MAX_FILES,safe_path
from site_backup_restore_scope import SCOPES,directory_identity
from site_hosting_transaction import require
DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC

def matched_scopes(live,candidate,identity):
    allowed={"public","data"}|({"app"} if identity["runtime"]!="php" else set())
    required={"public"}|({"app"} if identity["runtime"]!="php" else set())
    names=set(os.listdir(candidate))
    require(required<=names<=allowed and (set(os.listdir(live))&SCOPES)==names,
            "a restauração deve preservar todos os escopos atuais")
    return {name:{"original":directory_identity(live,name),"candidate":directory_identity(candidate,name)}
            for name in sorted(names)}

def promote(live,candidate,identity,site_gid,www_gid,*,guard):
    uid=identity["uid"]
    require(os.geteuid()==0 and type(uid) is int and uid>0 and type(site_gid) is int and site_gid>0
            and type(www_gid) is int and www_gid>0 and callable(guard) and guard() is True,
            "promoção exige coordenador e site inativo")
    root=os.fstat(candidate);orig=os.fstat(live)
    require(root.st_uid==uid and root.st_gid==site_gid and stat.S_IMODE(root.st_mode)==0o700
            and root.st_dev==orig.st_dev and root.st_ino!=orig.st_ino,"candidato de promoção divergente")
    scopes=matched_scopes(live,candidate,identity);count=[0,0]
    def visit(parent,name,parts):
        require(guard() is True and len(parts)<=16,"prova de promoção perdida")
        if len(parts)>1:safe_path("/".join(parts))
        before=os.stat(name,dir_fd=parent,follow_symlinks=False)
        is_dir=stat.S_ISDIR(before.st_mode)
        require(before.st_dev==root.st_dev and before.st_uid==uid and before.st_gid==site_gid
                and (is_dir and stat.S_IMODE(before.st_mode)==0o700 or
                     stat.S_ISREG(before.st_mode) and before.st_nlink==1 and stat.S_IMODE(before.st_mode)==0o600),
                "entrada candidata insegura")
        count[0 if is_dir else 1]+=1
        require(max(count)<=MAX_FILES,"candidato extenso")
        fd=os.open(name,DIR if is_dir else READ,dir_fd=parent)
        try:
            current=os.fstat(fd)
            require((current.st_dev,current.st_ino,current.st_mode,current.st_uid,current.st_gid)==
                    (before.st_dev,before.st_ino,before.st_mode,before.st_uid,before.st_gid),"entrada candidata mudou")
            if is_dir:
                for child in sorted(os.listdir(fd)):visit(fd,child,(*parts,child))
            public=parts[0]=="public"
            gid=www_gid if public else site_gid
            mode=(0o750 if is_dir else 0o640) if public else (0o700 if is_dir else 0o600)
            # The service has CAP_CHOWN but deliberately not CAP_FOWNER.
            # The site has no processes and the candidate is private. Adopt
            # each pinned inode temporarily, set its mode, then restore the
            # exact site owner. No capability expansion or live inode change.
            os.fchown(fd,0,0);os.fchmod(fd,mode);os.fchown(fd,uid,gid);os.fsync(fd)
            after=os.fstat(fd);named=os.stat(name,dir_fd=parent,follow_symlinks=False)
            require((after.st_dev,after.st_ino,after.st_uid,after.st_gid,stat.S_IMODE(after.st_mode))==
                    (before.st_dev,before.st_ino,uid,gid,mode) and named.st_ino==after.st_ino
                    and named.st_dev==after.st_dev,"metadados candidatos divergentes")
        finally:os.close(fd)
    for name in scopes:visit(candidate,name,(name,))
    require(guard() is True and matched_scopes(live,candidate,identity)==scopes,"escopos candidatos mudaram")
    # Root owns the enclosing rollback directory after successful materialization.
    os.fchown(candidate,0,0);os.fchmod(candidate,0o700);os.fsync(candidate)
    require(os.fstat(candidate).st_uid==0 and os.fstat(candidate).st_gid==0
            and stat.S_IMODE(os.fstat(candidate).st_mode)==0o700,"originais não protegidos")
    return scopes
