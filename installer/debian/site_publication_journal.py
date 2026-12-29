"""Atomic private publication checkpoint. Only trusted root adapters use it.

It never infers success from a process exit or restarts an uncertain mutation.
The inventory fingerprint is immutable. An explicit retry may resume only a
stage whose independent verifier has already established a safe retry boundary.
"""
import json
import os
from pathlib import Path
import re
import stat
import time

from site_publication_plan import PublicationTarget, STAGES
from site_hosting_transaction import directory, journal, lock, require

STATE=Path("/var/lib/vps-control-hosting/publication")
JOB=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
STATUS={"running","pending","failed","review","done"}
KEYS={"fingerprint","stage","status","job","attempts","updated_at"}


def validate(value,target):
    require(isinstance(target,PublicationTarget) and isinstance(value,dict) and set(value)==KEYS
            and value["fingerprint"]==target.fingerprint and value["stage"] in STAGES
            and value["status"] in STATUS and isinstance(value["job"],str) and JOB.fullmatch(value["job"])
            and type(value["attempts"]) is int and 1<=value["attempts"]<=1000
            and type(value["updated_at"]) is int and value["updated_at"]>0,
            "diario de publicacao divergente")
    require((value["status"]=="done")==(value["stage"]=="complete" and value["status"]!="running"),
            "estado final divergente")
    return value


def start_record(target,stage,job,previous=None,*,verified_retry=False,now=None):
    require(stage in STAGES and type(verified_retry) is bool,"etapa invalida")
    attempts=1
    if previous is not None:
        validate(previous,target)
        require(previous["status"] in {"pending","failed"},"publicacao em execucao, concluida ou incerta")
        require(previous["stage"]==stage,"etapa divergente; verificar evidencias")
        if previous["status"]=="failed":
            require(verified_retry and previous["job"]!=job,"nova tentativa verificada obrigatoria")
            attempts=previous["attempts"]+1
        else:
            require(previous["job"]==job,"protocolo de publicacao divergente")
            attempts=previous["attempts"]
    return validate({"fingerprint":target.fingerprint,"stage":stage,"status":"running","job":job,
                     "attempts":attempts,"updated_at":int(time.time() if now is None else now)},target)


def end_record(target,previous,job,stage,*,next_stage=None,safe_failure=False,now=None):
    validate(previous,target)
    require(previous["status"]=="running" and previous["job"]==job and previous["stage"]==stage,
            "execucao de publicacao divergente")
    require(type(safe_failure) is bool,"falha invalida")
    result=dict(previous,updated_at=int(time.time() if now is None else now))
    if next_stage is None:
        require(stage!="complete","conclusao exige verificacao")
        result["status"]="failed" if safe_failure else "review"
    else:
        require(not safe_failure and next_stage in STAGES,"transicao invalida")
        if stage=="complete":
            require(next_stage=="complete","estado final divergente")
        else:
            expected=STAGES[STAGES.index(stage)+1]
            if stage=="reserve" and target.site.local:expected="complete"
            require(next_stage==expected,"etapa incompleta ou saltada")
        result.update(stage=next_stage,status="done" if next_stage=="complete" else "pending")
    return validate(result,target)


class PublicationJournal:
    def __init__(self,target,state=STATE):
        require(os.name=="posix" and os.geteuid()==0,"requer root")
        require(isinstance(target,PublicationTarget),"site invalido")
        self.target=target;self.state=Path(state)
        directory(self.state.parent,private=True)
        self.state.mkdir(mode=0o700,exist_ok=True)
        directory(self.state,private=True)
        self.path=self.state/(target.site.slug+".json")

    def read(self):
        try:fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except FileNotFoundError:return None
        try:
            info=os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                    and stat.S_IMODE(info.st_mode)==0o600 and 1<=info.st_size<=4096,"diario inseguro")
            data=os.read(fd,4097);require(len(data)==info.st_size,"diario alterado")
            return validate(json.loads(data),self.target)
        finally:os.close(fd)

    def begin(self,stage,job,*,verified_retry=False):
        with lock(self.state):
            previous=self.read()
            value=start_record(self.target,stage,job,previous,verified_retry=verified_retry)
            journal(self.path,value,initial=previous is None)
            return value

    def end(self,job,stage,*,next_stage=None,safe_failure=False):
        with lock(self.state):
            value=end_record(self.target,self.read(),job,stage,next_stage=next_stage,safe_failure=safe_failure)
            journal(self.path,value)
            return value
