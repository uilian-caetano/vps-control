"""Actual authenticated restoration of one existing PHP publication.

The active hosting parent holds native Certbot locks; the exact child has
maintenance/account locks and scoped no-swap unit. No external operation
can be submitted until the independent launcher/queue protocol is wired.
"""
import os,pwd,re,subprocess
from pathlib import Path
from site_backup_active_boundary import material as source_material
from site_backup_active_unit import prove_active_unit
from site_backup_active_restore_unit import prove_active_restore_unit
from site_backup_active_locks import prove as native_proof
from site_backup_active_maintenance import Maintenance,prove_current,recover,syntax
from site_backup_active_runtime import published_runtime_health,maintenance_health,maintenance_window
from site_backup_cgroup import ACTIVE_RESTORE_UNIT
from site_backup_restore_runtime import common_material,restore
from site_backup_transaction import digest
from site_backup_quiescence import require_only_uid_process
from site_hosting_transaction import require
from site_removal import wait_idle
from activate_hosting_site import reload_services
from site_dependency_maintenance import service_proof
from release_compatibility import compatible_pair
from site_redis_maintenance import locked
from site_publication_journal import JOB
from site_specs import SiteSpec

MINIMUM=288
SHA=re.compile(r"[a-f0-9]{64}\Z")
def contract(params):
    require(type(params) is dict and params.get("action") in ("backup-active-restore-plan","backup-active-restore-apply"),
            "pedido de restauração ativa inválido")
    apply=params["action"].endswith("-apply")
    keys={"action","slug","fingerprint","archive_id"}|({"approval","snapshot","downtime"} if apply else set())
    require(set(params)==keys and all(type(params[k]) is str and SHA.fullmatch(params[k]) for k in ("fingerprint","archive_id")),
            "contrato de restauração ativa divergente")
    SiteSpec(params["slug"],"restore.example.net")
    if apply:require(params["snapshot"] is params["downtime"] is True and type(params["approval"]) is str
                     and SHA.fullmatch(params["approval"]),"confirmação de pausa e snapshot obrigatória")
    return params

class Context:
    def __init__(self,params,proof):
        contract(params);self.slug=params["slug"];self.fp=params["fingerprint"];self.native=proof
        self.prepared=False;self.compact=None;self.expected=None;self.adapter=None
        require(native_proof(proof),"locks de renovação não comprovados")
    def source(self,*,paused=False,recovering=False,worker=None):
        return source_material(self.slug,self.fp,native_locks_proven=lambda:native_proof(self.native),
                               disabled_backup=self.folder/"http" if paused else None,
                               recovery_backup=self.folder/"http" if recovering else None,
                               worker=worker,pending_restore=self.compact,scoped_restore=True)
    def material(self,params,pair):
        require(contract(params)["slug"]==self.slug and params["fingerprint"]==self.fp
                and pair==compatible_pair(MINIMUM),"release de restauração ativa divergente")
        source,http=self.source();policy,mount=prove_active_restore_unit(self.slug)
        require(published_runtime_health(self.slug,http),"publicação ativa não comprovada")
        state,mount,ring,source=common_material(params,pair,source,policy,mount,ACTIVE_RESTORE_UNIT)
        state["operation"]="active-restore";self.expected=state;self.http=http
        self.uid=state["site"]["uid"]
        require(native_proof(self.native),"travas perdidas")
        return state,mount,ring,source
    def prepare(self,folder,compact,state):
        require(state==self.expected and self.compact is None and type(compact) is str
                and re.fullmatch(r"[a-f0-9]{32}",compact),"plano ativo mudou")
        self.folder=Path(folder);self.compact=compact;self.prepared=True
        self.adapter=Maintenance(self.http,self.http["maintenance"],self.folder/"http",
                 boundary=lambda:native_proof(self.native),syntax=syntax,reload_services=reload_services,
                 wait_idle=self.wait,prove_active=lambda:self.active(state),prove_paused=lambda:maintenance_health(self.http))
    def wait(self):
        wait_idle(self.uid,timeout=20);require_only_uid_process(self.uid);return True
    def active(self,state):
        require(state==self.expected and native_proof(self.native),"plano ativo divergente")
        try:
            current,http=self.source()
            return digest(current)==state["source"] and http==self.http and digest(service_proof())==state["protected"] and published_runtime_health(self.slug,http)
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):return False
    def pause(self,state):
        require(self.prepared and self.active(state),"origem ativa divergente")
        return self.adapter.pause() and self.paused(state)
    def paused(self,state,worker=None):
        require(self.prepared and state==self.expected and native_proof(self.native),"pausa de restauração divergente")
        current,http=self.source(paused=True,worker=worker)
        return digest(current)==state["source"] and http==self.http and digest(service_proof())==state["protected"]
    def resume(self,state):
        require(self.paused(state),"retomada sem manutenção comprovada")
        return self.adapter.resume()
    def resume_original(self,state):
        require(self.prepared and state==self.expected,"retomada original sem plano")
        if not self.adapter.resume_started:
            return self.adapter.resume()
        # Caller proved all original scope inodes. With an earlier resume
        # attempt, use the separate exact recovery receipt only if still
        # paused; unknown or partially published states remain review.
        require(self.paused(state),"retomada anterior inconclusiva")
        return recover(self.http,self.http["maintenance"],self.folder/"http",
                       boundary=lambda:native_proof(self.native),syntax=syntax,reload_services=reload_services,
                       prove_active=lambda:self.active(state),parent_recovery=True)

def run(params,job,proof):
    require(type(job) is str and JOB.fullmatch(job),"job ativo inválido")
    ctx=Context(params,proof)
    if params["action"].endswith("-plan"):
        return locked(job,lambda pair:{"site":params["slug"],"archive_id":params["archive_id"],"approval":digest(ctx.material(params,pair)[0])})
    require(params["snapshot"] is params["downtime"] is True and maintenance_window(),"janela de manutenção obrigatória")
    return locked(job,lambda pair:restore(params,job,pair,active=ctx),mutating=True)
