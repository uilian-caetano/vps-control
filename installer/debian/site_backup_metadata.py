"""Generation-bound metadata only for backup preparation/key/list operations.
An active site's writers need not stop because no file contents, database
rows, publication config or services are modified. Restore and capture
continue to require their independent quiescence proof.
"""
import grp,os,re
from pathlib import Path
from site_specs import SiteSpec
from site_backup_manifest import site_identity
from site_backup_quiescence import reserved_boundary
from site_backup_restore_retained import retained
from site_hosting_transaction import require
from site_publication_inventory import load
from provision_site_account import read_manifest,manifest_path,verify
from site_removal_quarantine import expected_directory,no_nested_mounts
FP=re.compile(r"[a-f0-9]{64}\Z")
def metadata_boundary(slug,fingerprint):
    require(os.geteuid()==0 and type(fingerprint) is str and FP.fullmatch(fingerprint),"fronteira de inventário inválida")
    target,state,occupied=load(slug);site=target.site
    require(target.fingerprint==fingerprint and state in ("reserved","active"),"site ou geração divergente")
    if state=="reserved":return reserved_boundary(slug,fingerprint)
    require(not site.local and target.runtime in ("php","python-wsgi","python-asgi"),"site ativo divergente")
    account=read_manifest(manifest_path(slug));verify(site,account)
    root=Path(site.root).parent;www=grp.getgrnam("www-data").gr_gid
    current=expected_directory(root,account["uid"],www);expected_directory(Path(site.root),account["uid"],www)
    require(root.resolve()==root,"raiz de site não canônica")
    no_nested_mounts(root,Path("/proc/self/mountinfo").read_text())
    ident=site_identity(site,target.id,target.created_at,account["uid"],runtime=target.runtime)
    previous=retained(root,ident)
    # No requirement to scan/stop the UID in the metadata-only active path.
    require(load(slug)==(target,state,occupied),"inventário de site mudou")
    result={"site":ident,"fingerprint":fingerprint,"state":"active","source_device":current.st_dev,"source_inode":current.st_ino}
    if previous:result["retained"]=previous
    return result
