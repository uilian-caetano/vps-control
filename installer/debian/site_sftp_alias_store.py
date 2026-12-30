"""Durable single-record CAS for generation changes in the SFTP coordinator.

Never reads password material or changes a systemd unit. The production
coordinator supplies the actual lock proof and independently verified disk
and runtime checks. Every write is one atomic journal with fsync; pending
intent cannot be discarded or autocommitted after a crash.
"""
import json,os
from pathlib import Path
from site_hosting_transaction import directory,journal,lock,require
from site_sftp_store import read_bytes
from site_sftp_alias_startup import generation,canonical_names,read_generation,read_intent,intent
from site_sftp_mixed_inventory import validate

FILE="login-generations.json"
MAX=512*1024

def snapshot(committed,pending=None):
    committed=read_generation(committed)
    if pending is not None:
        pending=read_intent(pending)
        require(committed==pending["old"],"geração confirmada divergente")
    return {"version":1,"committed":committed,"pending":pending}

def checked(value):
    require(type(value) is dict and set(value)=={"version","committed","pending"}
            and type(value["version"]) is int and value["version"]==1,"estado de login inválido")
    require(value==snapshot(value["committed"],value["pending"]),"estado de login não canônico")
    return value

class Store:
    def __init__(self,state,prove):
        self.state=Path(state);self.path=self.state/FILE
        require(callable(prove),"prova de locks obrigatória")
        self.prove=prove

    def read(self):
        directory(self.state,private=True)
        if not os.path.lexists(self.path):return None
        value=checked(json.loads(read_bytes(self.path,0o600,MAX)))
        return value

    def _cas(self,expected,new):
        directory(self.state,private=True)
        require(self.prove() is True,"locks SFTP não comprovados")
        with lock(self.state):
            require(self.prove() is True and self.read()==expected,"estado de login alterado")
            require(len(json.dumps(new,sort_keys=True).encode())+1<=MAX,"estado de login extenso")
            journal(self.path,checked(new),initial=expected is None)
            require(self.read()==new and self.prove() is True,"estado de login não comprovado")
        return new

    def initialize(self,registry,verify):
        # Only a separately proven canonical runtime may become the baseline.
        records=validate(registry)
        require(self.read() is None and verify(records) is True,"inicialização de login recusada")
        return self._cas(None,snapshot(generation(records,canonical_names(records))))

    def begin(self,expected,proposal,verify):
        expected=checked(expected);proposal=read_intent(proposal)
        require(expected["pending"] is None and proposal["direction"]=="forward"
                and proposal["old"]==expected["committed"] and verify(proposal) is True,
                "intenção de login recusada")
        return self._cas(expected,snapshot(expected["committed"],proposal))

    def reverse(self,expected,verify):
        expected=checked(expected);p=expected["pending"]
        require(p is not None and p["direction"]=="forward" and verify(p) is True,
                "rollback de login não comprovado")
        reverse=intent(p["old"],p["new"],p["job"],p["owner"],"rollback",
                       p["release"],p["old_manifest"],p["new_manifest"])
        return self._cas(expected,snapshot(expected["committed"],reverse))

    def finish(self,expected,registry,verify):
        expected=checked(expected);p=expected["pending"]
        require(p is not None,"não há intenção de login")
        target=p["new"] if p["direction"]=="forward" else p["old"]
        require(validate(registry)==target["records"] and verify(p,target) is True,
                "commit de login sem prova do runtime e registro")
        return self._cas(expected,snapshot(target))
