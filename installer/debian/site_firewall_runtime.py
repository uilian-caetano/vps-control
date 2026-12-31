"""Exact managed web firewall adapter, restricted to disposable proof.

No panel endpoint or live host activation. The real fixture is network-none
systemd on Debian; production still needs independent origin/console proof.
No external rule reads, arbitrary command strings, flush or SSH mutation.
"""
import os,re,subprocess
from pathlib import Path
from site_firewall_inventory import TABLE,ENV,parse
from site_firewall_ownership import (snapshot,bound_plan,owned,commit,restore_marker,
                                     inspect,current_boot,current_namespace,absent)
from site_firewall_transaction import batch,apply as transaction
from site_hosting_transaction import require,directory,journal
from site_hosting_tls_transaction import read_record

def disposable():
    return (os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0
            and Path("/.dockerenv").is_file() and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"})

FIXTURE=Path("/var/lib/cdns-firewall-fixture")

def public_state(value):
    return {"present":value["present"],"addresses":value["addresses"]}

class Runtime:
    def __init__(self,marker,history,action,address,job,protected,release,services,*,runner=subprocess.run):
        require(disposable() is True,"ambiente firewall descartável obrigatório")
        self.marker=Path(marker);self.history=Path(history)
        require(self.marker==FIXTURE/"ownership.json" and self.history==FIXTURE/"jobs"
                and FIXTURE.resolve()==FIXTURE and type(job) is str and re.fullmatch(r"[a-f0-9]{32}",job),
                "caminho ou job de firewall descartável inválido")
        directory(self.marker.parent,private=True);directory(self.history,private=True)
        self.action=action;self.address=address;self.job=job
        self.protected_fn=protected;self.release_fn=release;self.services_fn=services
        self.runner=runner;self.before=None;self.after=None
        self.forward=None;self.reverse=None;self.applied=False
        self.boot=current_boot();self.namespace=current_namespace()
        self.history_file=self.history/(job+".json")
        require(len(list(self.history.iterdir()))<64,"histórico de firewall exige revisão")
        for path in self.history.iterdir():
            require(path.suffix==".json" and read_record(path).get("phase") in ("done","rolled_back"),
                    "histórico firewall inconclusivo")
    def scope(self):
        require(disposable() is True and current_boot()==self.boot and current_namespace()==self.namespace,
                "fronteira firewall mudou")
    def observe(self,protected):
        self.scope();value=snapshot(protected,runner=self.runner);self.scope()
        return value
    def preflight(self):
        self.scope();protected=self.protected_fn();release=self.release_fn();services=self.services_fn()
        current,plan=bound_plan(self.marker,protected,self.action,self.address,release=release,services=services,runner=self.runner)
        self.scope()
        if self.before is None:
            self.before=current;self.plan=plan;self.origin=protected;self.release=release
            self.forward=batch(plan["before"],plan["after"],protected)
            self.reverse=batch(plan["after"],plan["before"],protected)
        else:require(current==self.before and plan==self.plan and protected==self.origin and release==self.release,
                     "plano firewall mudou")
        return public_state(current),protected,current["present"],plan["release"],services
    def record(self,row,*,initial):
        self.scope();require(row["job"]==self.job and row["plan"]==self.plan,"journal firewall divergente")
        journal(self.history_file,row,initial=initial)
    def inventory(self,protected):
        require(protected==self.origin,"origens protegidas mudaram")
        current=self.observe(protected)
        require(current==self.before or (self.after is not None and current==self.after),
                "objeto firewall não comprovado")
        return public_state(current)
    def transition(self,body):
        require(type(body) is str and self.forward is not None and self.reverse is not None,"lote firewall inconclusivo")
        if body==self.forward:
            require(not self.applied and self.observe(self.origin)==self.before and owned(self.marker,self.before),
                    "origem firewall mudou")
            return body
        require(body==self.reverse and self.applied and self.after is not None
                and self.observe(self.origin)==self.after,"rollback firewall não comprovado")
        require(owned(self.marker,self.before) or owned(self.marker,self.after),"marcador mudou")
        if self.before==absent():
            # Delete the exact observed kernel table handle, not a same-name
            # replacement. The disposable kernel fixture must prove syntax.
            raw=self.runner(["/usr/sbin/nft","-j","-n","list","table","inet",TABLE],check=True,
                            capture_output=True,text=True,timeout=10,env=ENV).stdout
            require(inspect(raw,self.origin,self.boot,self.namespace)==self.after,"tabela de rollback mudou")
            handles=[row["table"]["handle"] for row in parse(raw) if "table" in row]
            require(len(handles)==1 and type(handles[0]) is int and handles[0]>0,"handle firewall inválido")
            return "delete table inet handle "+str(handles[0])+"\n"
        return body
    def check(self,body):
        self.scope();command=self.transition(body)
        result=self.runner(["/usr/sbin/nft","-c","-f","-"],input=command,text=True,stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,timeout=10,env=ENV)
        self.scope();return result.returncode==0
    def apply(self,body):
        self.scope();command=self.transition(body)
        result=self.runner(["/usr/sbin/nft","-f","-"],input=command,text=True,stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,timeout=10,env=ENV)
        self.scope()
        if result.returncode!=0:return False
        current=self.observe(self.origin)
        if body==self.forward:
            require(public_state(current)==self.plan["after"] and current["present"] is True
                    and (self.before==absent() or current["identity"]==self.before["identity"]),
                    "transação firewall não comprovada")
            self.after=current;self.applied=True
        else:require(current==self.before,"rollback de firewall divergente")
        return True
    def protected(self,services):
        self.scope()
        return self.services_fn()==services and self.protected_fn()==self.origin and self.release_fn()==self.release
    def commit(self,value):
        require(self.applied and value==public_state(self.after) and self.observe(self.origin)==self.after,"candidato firewall inconclusivo")
        return commit(self.marker,self.before,self.after,applied_exactly=True)
    def ownership(self,value):
        current=self.observe(self.origin)
        return public_state(current)==value and owned(self.marker,current)
    def restore_marker(self,before,after):
        require(before==public_state(self.before) and after==public_state(self.after),"rollback divergente")
        return restore_marker(self.marker,self.before,self.after,self.observe(self.origin),rollback_proved=True)

def execute(runtime,approved,*,confirmed=False,snapshot=False,console=False):
    # Runtime constructor and every operation require disposable proof.
    require(disposable() is True,"firewall real ainda não autorizado")
    return transaction(runtime,runtime.action,runtime.address,runtime.job,approved,
                       confirmed=confirmed,snapshot=snapshot,console=console)
