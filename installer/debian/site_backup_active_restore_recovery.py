"""Parent recovery of exact PHP publication after an interrupted restore.

No archive replay, new swap or mixed scope publication. If every original
inode is intact it can serve the original; if the completed, verified swap
is exact it can serve the approved restored generation. Any other state
remains in review. Root-private retained directories are never deleted.
"""
import os,stat,subprocess
from pathlib import Path
from site_backup_active_restore_runtime import contract,MINIMUM
from site_backup_restore_runtime import RESTORATIONS
from site_backup_active_restore_unit import NAME
from site_backup_active_boundary import material as source_material
from site_backup_active_locks import prove
from site_backup_active_runtime import published_runtime_health
from site_backup_active_maintenance import recover as recover_config
from site_backup_restore_scope import directory_identity
from site_backup_restore_promote import matched_scopes,DIR
from site_backup_restore_transaction import plan as scope_plan
from site_backup_maintenance import exact_folder
from site_backup_transaction import digest
from site_hosting_transaction import require,journal,sync_directory
from site_hosting_tls_transaction import read_record
from site_publication_journal import JOB
from release_compatibility import compatible_pair
from activate_hosting_site import syntax,reload_services
from site_backup_restore_unit import site_path

def choose_scopes(original,observed,tx,*,pair_observed=None,reverse=None):
    """Pure decision; only exact original or fully committed restoration."""
    require(type(original) is dict and type(observed) is dict and set(original)==set(observed),"escopos atuais divergentes")
    if observed==original:
        # Exact original inodes may resume even if interruption was before
        # first swap. Keep review rather than inventing a successful restore.
        rolled=(type(tx) is dict and tx.get("phase")=="rolled_back" and tx.get("completed")==[]
                and (reverse is None or reverse.get("phase")=="done"))
        if rolled:
            scopes=scope_plan(tx["plan"])["scopes"]
            rolled=({name:row["original"] for name,row in scopes.items()}==original and pair_observed==scopes)
        return "rolled_back" if rolled else "review"
    require(type(tx) is dict and tx.get("phase")=="done" and tx.get("completed")==sorted(original)
            and reverse is None,"troca de restauração inconclusiva")
    scopes=scope_plan(tx["plan"])["scopes"]
    require({name:row["original"] for name,row in scopes.items()}==original
            and observed=={name:row["candidate"] for name,row in scopes.items()}
            and pair_observed=={name:{"original":row["candidate"],"candidate":row["original"]} for name,row in scopes.items()},
            "restauração confirmada não corresponde aos inodes")
    return "done"

def protect_wrapper(root,folder,compact,uid):
    wrapper=root/(".restore-"+compact);final=folder/"candidate.json";initial=folder/"candidate-created.json"
    if not os.path.lexists(wrapper):
        require(not os.path.lexists(final) and not os.path.lexists(initial),"wrapper retido ausente");return None
    saved=read_record(final if os.path.lexists(final) else initial)
    require(type(saved) is dict and set(saved)=={"wrapper","candidate"},"recibo do candidato inválido")
    mode=stat.S_IMODE(wrapper.lstat().st_mode)
    require(mode in (0o700,0o711) and list(exact_folder(wrapper,mode))==saved["wrapper"],"wrapper retido divergente")
    candidate=wrapper/"candidate";owner=candidate.lstat().st_uid
    require(owner in (0,uid) and list(exact_folder(candidate,0o700,owner))==saved["candidate"]
            and list(wrapper.iterdir())==[candidate],"inode do candidato divergente")
    if mode==0o711:wrapper.chmod(0o700);sync_directory(wrapper);sync_directory(root)
    require(list(exact_folder(wrapper,0o700))==saved["wrapper"],"proteção do candidato não comprovada")
    return candidate

def recover(params,job,proof,*,stopped,recovery_locked):
    require(contract(params)["action"]=="backup-active-restore-apply" and JOB.fullmatch(job)
            and prove(proof) and stopped() is True,"recuperação de restauração ativa não comprovada")
    slug=params["slug"];fp=params["fingerprint"];compact=job.replace("-","");folder=RESTORATIONS/compact;root=site_path(slug)
    def action(pair):
        require(pair==compatible_pair(MINIMUM),"release de recuperação incompatível")
        def source(recovery=None,pending=None):
            return source_material(slug,fp,native_locks_proven=lambda:prove(proof),recovery_backup=recovery,
                                   pending_restore=pending,recovering_restore=pending is not None)
        if not os.path.lexists(folder):
            _,http=source();require(published_runtime_health(slug,http),"publicação anterior não comprovada");return True
        exact_folder(folder,0o700);marker=folder/"state.json";row=read_record(marker);expected=row.get("plan")
        require(set(row)=={"version","job","phase","plan"} and row["version"]==1 and row["job"]==compact
                and row["phase"] in ("preparing","review","done","rolled_back") and type(expected) is dict
                and expected.get("operation")=="active-restore" and digest(expected)==params["approval"]
                and expected["site"]["slug"]==slug and expected["site"]["runtime"]=="php","diário de restauração não aprovado")
        original=expected["scopes"];fd=os.open(root,DIR)
        try:
            require(set(os.listdir(fd))&{"public","data","app"}==set(original),"escopos ativos divergentes")
            observed={name:directory_identity(fd,name) for name in original}
            tx=read_record(folder/"transaction.json") if os.path.lexists(folder/"transaction.json") else None
            reverse=read_record(folder/"reverse.json") if os.path.lexists(folder/"reverse.json") else None
            if tx is not None:
                plan=scope_plan(tx["plan"])
                require(tx["job"]==compact and plan["site"]==expected["site"] and plan["archive_id"]==params["archive_id"]
                        and plan["fingerprint"]==fp and plan["release"]==expected["release"]
                        and plan["protected"]==expected["protected"]
                        and {n:r["original"] for n,r in plan["scopes"].items()}==original,"diário de troca divergente")
            candidate=protect_wrapper(root,folder,compact,expected["site"]["uid"])
            paired=None
            if tx is not None:
                require(candidate is not None,"candidato de troca ausente")
                cfd=os.open(candidate,DIR)
                try:paired=matched_scopes(fd,cfd,expected["site"])
                finally:os.close(cfd)
            outcome=choose_scopes(original,observed,tx,pair_observed=paired,reverse=reverse)
        finally:os.close(fd)
        pause=folder/"http"
        recovery=pause if os.path.lexists(pause/"deactivation.json") else None
        current,http=source(recovery,compact)
        require(digest(current)==expected["source"],"origem de recuperação diverge do plano")
        def boundary():
            current,_=source(recovery,compact)
            fd=os.open(root,DIR)
            try:exact={n:directory_identity(fd,n) for n in observed}==observed
            finally:os.close(fd)
            return exact and digest(current)==expected["source"] and stopped() is True
        def healthy():
            try:
                value,live=source(None,compact)
                return digest(value)==expected["source"] and published_runtime_health(slug,live)
            except (RuntimeError,OSError,ValueError,subprocess.SubprocessError):return False
        if recovery is None:require(boundary() and healthy(),"publicação original não comprovada")
        else:require(recover_config(http,http["maintenance"],pause,boundary=boundary,syntax=syntax,
                                    reload_services=reload_services,prove_active=healthy,parent_recovery=True),
                     "retomada de restauração não comprovada")
        # Do not alter a done/rolled_back phase to review except if the
        # observed exact original was not a completed certified rollback.
        journal(marker,{**row,"phase":outcome})
        return True
    return recovery_locked(job,action)
