"""Read-only material and exact PHP pause/resume boundary.

Caller holds panel/account locks and Certbot native locks, must prove that
the selected site is managed, active PHP, SFTP revoked and no optional DB.
This is not connected to a live queue yet. File data never read as root.
"""
import grp,os,re
from pathlib import Path
from site_backup_manifest import site_identity
from site_backup_restore_retained import retained
from site_hosting_transaction import require,digest
from site_backup_transaction import digest as json_digest
from site_removal_public import resources
from site_removal import optional_runtime_absent
from site_removal_quarantine import expected_directory,no_nested_mounts
from site_optional_database_host_inventory import guard_site_removal
from site_optional_database_inventory import require_unassigned
from site_publication_inventory import load
from provision_site_account import read_manifest,manifest_path,verify
from activate_hosting_site import read_ips,services
from site_removal_renewal import verify_renewal
from activate_hosting_tls import lineage
from site_backup_quiescence import require_only_uid_process
FP=re.compile(r"[a-f0-9]{64}\Z")

def material(slug,fingerprint,*,native_locks_proven,disabled_backup=None,recovery_backup=None,worker=None,pending_restore=None,recovering_restore=False):
    require(os.geteuid()==0 and type(fingerprint) is str and FP.fullmatch(fingerprint)
            and callable(native_locks_proven) and native_locks_proven() is True,
            "fronteira de manutenção e renovação obrigatória")
    target,state,occupied=load(slug);site=target.site
    require(state=="active" and not site.local and target.runtime=="php" and target.fingerprint==fingerprint,
            "site ativo PHP divergente")
    account=read_manifest(manifest_path(slug));verify(site,account)
    optional_runtime_absent(target);guard_site_removal(slug);require_unassigned(slug)
    root=Path(site.root).parent;gid=grp.getgrnam("www-data").gr_gid
    info=expected_directory(root,account["uid"],gid);expected_directory(Path(site.root),account["uid"],gid)
    require(root.resolve()==root,"raiz de site não canônica")
    no_nested_mounts(root,Path("/proc/self/mountinfo").read_text())
    ident=site_identity(site,target.id,target.created_at,account["uid"],runtime="php")
    require(pending_restore is None or (type(pending_restore) is str and re.fullmatch(r"[a-f0-9]{32}",pending_restore)), "job de restauração divergente")
    previous=retained(root,ident,pending=pending_restore,recovery_pending=recovering_restore)
    from site_backup_active_maintenance import render
    ips=read_ips();tls_present=os.path.lexists(Path("/var/lib/vps-control-hosting")/("tls-"+slug+".json"))
    maintenance=render(slug,target.names,ips,tls_present)
    runtime=resources(target,ips,occupied,disabled_backup=disabled_backup,recovery_backup=recovery_backup,maintenance_body=maintenance)
    require((runtime["tls"] is not None)==tls_present,"TLS de manutenção divergente")
    runtime["maintenance"]=maintenance;runtime["addresses"]=sorted(ips);runtime["domains"]=list(target.names)
    if runtime["tls"] is not None:
        lineage(runtime["tls"])
        renewal,body,st=verify_renewal(runtime["tls"])
        cert={"path":str(renewal),"sha256":digest(body),"inode":[st.st_dev,st.st_ino]}
    else:
        from site_removal import absent_certificate
        absent_certificate(slug);cert=None
    if recovery_backup is None:services()
    if disabled_backup is not None:require_only_uid_process(account["uid"],worker)
    else:require(worker is None,"worker inesperado antes da pausa")
    expected={"site":ident,"fingerprint":fingerprint,"source_device":info.st_dev,"source_inode":info.st_ino,
              "retained":previous,"runtime":{"files":{str(p):digest(body) for p,body in runtime["files"].items()},
              "link":str(runtime["link"]),"renewal":cert,"maintenance":digest(maintenance)}}
    require(native_locks_proven() is True,"trava de renovação perdida")
    return expected,runtime
