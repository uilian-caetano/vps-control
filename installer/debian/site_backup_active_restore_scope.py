"""Exact maintenance + protected scope swap adapter, no queue entry.

The caller independently verifies approved archive, manifests, directory
descriptors, native Certbot and site locks, selected no-swap unit and worker
UID. This adapter neither derives those authorities nor reads site contents.
Directory operations and publication recovery reuse the existing proven
reserved swap and active backup maintenance adapters.
"""
from pathlib import Path
from site_backup_active_restore_transaction import plan
from site_backup_restore_transaction import plan as scope_plan
from site_backup_restore_promote import matched_scopes
from site_backup_restore_scope import exchange
from site_backup_active_maintenance import Maintenance,prove_current,recover
from site_backup_maintenance import exact_folder
from site_hosting_transaction import require,journal,directory
from site_hosting_tls_transaction import read_record

class Swap:
    def __init__(self,scope,live,candidate,folder,wrapper,candidate_path,wrapper_id,candidate_id,paused,guard,verify_live):
        self.scope=scope_plan(scope);self.live=live;self.candidate=candidate
        self.folder=Path(folder);self.wrapper=Path(wrapper);self.candidate_path=Path(candidate_path)
        self.wrapper_id=wrapper_id;self.candidate_id=candidate_id
        self.paused=paused;self.guard=guard;self.verify_live=verify_live
    def preflight(self):return self.scope
    def observe(self):return matched_scopes(self.live,self.candidate,self.scope["site"])
    def inactive(self,expected):return expected==self.scope and self.paused() is True and self.guard() is True
    def protected(self,expected):
        return (expected==self.scope and exact_folder(self.wrapper,0o700)==self.wrapper_id
                and exact_folder(self.candidate_path,0o700)==self.candidate_id and self.guard() is True)
    def exchange(self,name,expected):
        require(self.inactive(self.scope) and self.protected(self.scope),"troca ativa sem fronteira")
        return exchange(self.live,self.candidate,name,expected)
    def record(self,row,initial):
        directory(self.folder,private=True);journal(self.folder/"transaction.json",row,initial=initial)
    def verify_restored(self,expected):
        return self.inactive(expected) and self.protected(expected) and self.verify_live(expected) is True
    def preserve_original(self,expected,after):
        return self.observe()==after and self.protected(expected)
    def rolled_back(self):
        row=read_record(self.folder/"transaction.json")
        return (row.get("phase")=="rolled_back" and row.get("plan")==self.scope and row.get("completed")==[]
                and self.observe()==self.scope["scopes"] and self.protected(self.scope))
    def reverse_committed(self,job,after,before):
        row=read_record(self.folder/"transaction.json")
        require(row=={"version":1,"job":job,"phase":"done","plan":self.scope,"completed":sorted(before)}
                and before==self.scope["scopes"] and self.observe()==after
                and self.inactive(self.scope) and self.protected(self.scope),"originais da troca não comprovados")
        marker=self.folder/"reverse.json"
        completed=sorted(before);state={"version":1,"job":job,"phase":"reverting","plan":self.scope,"completed":completed}
        journal(marker,state,initial=True)
        try:
            for name in reversed(tuple(completed)):
                require(self.inactive(self.scope) and self.protected(self.scope)
                        and self.observe()=={x:after[x] if x in completed else before[x] for x in before},
                        "escopo de reversão mudou")
                require(self.exchange(name,after[name]) is True,"troca inversa inconclusiva")
                completed.remove(name)
                require(self.observe()=={x:after[x] if x in completed else before[x] for x in before},
                        "inodes da reversão divergentes")
                journal(marker,{**state,"completed":list(completed)})
            require(self.observe()==before and self.inactive(self.scope) and self.protected(self.scope),"origem não comprovada")
            self.record({**row,"phase":"rolled_back","completed":[]},initial=False)
            journal(marker,{**state,"phase":"done","completed":[]});return True
        except BaseException:
            journal(marker,{**state,"phase":"review","completed":list(completed)});raise

class Active:
    def __init__(self,value,job,folder,swap,http,*,boundary,syntax,reload_services,wait_idle,prove_active,prove_paused):
        self.value=plan(value);self.job=job;self.folder=Path(folder);self.swap=swap;self.http=http
        self.boundary=boundary;self.syntax=syntax;self.reload=reload_services;self.prove_active=prove_active;self.prove_paused=prove_paused
        self.maintenance=Maintenance(http,http["maintenance"],self.folder/"http",boundary=boundary,
            syntax=syntax,reload_services=reload_services,wait_idle=wait_idle,
            prove_active=prove_active,prove_paused=prove_paused)
    def preflight(self):
        require(self.swap.preflight()==self.value["restore"] and self.boundary() is True,"plano ativo divergente")
        return {"restore":self.value["restore"],"publication":self.value["publication"]}
    def exact_scopes(self,expected,scopes):
        return expected==self.value and self.swap.observe()==scopes and self.swap.protected(self.value["restore"])
    def active_original(self,expected):
        return self.exact_scopes(expected,self.value["restore"]["scopes"]) and self.boundary() is True and self.prove_active() is True
    def original_scopes(self,expected,before):return self.exact_scopes(expected,before)
    def restored_scopes(self,expected,after):return self.exact_scopes(expected,after)
    def active_restored(self,expected,after):
        return self.restored_scopes(expected,after) and self.boundary() is True and self.prove_active() is True
    def paused(self,expected):
        if expected!=self.value or self.boundary() is not True:return False
        try:return (prove_current(self.http,self.http["maintenance"],self.folder/"http",paused=True)
                    and self.prove_paused() is True)
        except (OSError,ValueError,RuntimeError):return False
    def pause(self,expected):
        require(self.active_original(expected),"publicação anterior divergente")
        return self.maintenance.pause()
    def swap_adapter(self,expected):
        require(self.paused(expected),"site não pausado")
        return self.swap
    def record(self,row,initial):
        directory(self.folder,private=True);journal(self.folder/"active.json",row,initial=initial)
    def inner_rolled_back(self,expected):return expected==self.value and self.swap.rolled_back()
    def reverse_restored(self,expected,after,before):
        require(self.paused(expected),"rollback ativo sem manutenção")
        return self.swap.reverse_committed(self.job,after,before)
    def resume_restored(self,expected):
        require(expected==self.value and self.boundary() is True,"retomada divergente")
        return self.maintenance.resume()
    def resume_original(self,expected):
        require(self.original_scopes(expected,self.value["restore"]["scopes"]) and self.boundary() is True,
                "origem anterior não comprovada")
        if not self.maintenance.resume_started:return self.maintenance.resume()
        # Previous attempt failed; only exact maintenance + proven original
        # scopes is allowed to invoke the separate recovery record.
        require(self.paused(expected),"retomada anterior inconclusiva")
        return recover(self.http,self.http["maintenance"],self.folder/"http",boundary=self.boundary,
            syntax=self.syntax,reload_services=self.reload,prove_active=self.prove_active,parent_recovery=True)
