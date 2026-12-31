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

from site_publication_plan import PublicationTarget, stages_for, successor
from site_hosting_transaction import directory, journal, lock, require

STATE=Path("/var/lib/vps-control-hosting/publication")
JOB=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
STATUS={"running","pending","failed","review","done"}
KEYS={"fingerprint","stage","status","job","attempts","updated_at"}
DNS_WAIT_SECONDS=600


def validate(value,target):
    require(isinstance(target,PublicationTarget) and isinstance(value,dict) and set(value) in (KEYS,KEYS|{"dns_wait_until"},KEYS|{"reason"})
            and value["fingerprint"]==target.fingerprint and value["stage"] in stages_for(target)
            and value["status"] in STATUS and isinstance(value["job"],str) and JOB.fullmatch(value["job"])
            and type(value["attempts"]) is int and 1<=value["attempts"]<=1000
            and type(value["updated_at"]) is int and value["updated_at"]>0,
            "diario de publicacao divergente")
    require((value["status"]=="done")==(value["stage"]=="complete" and value["status"]!="running"),
            "estado final divergente")
    if "dns_wait_until" in value:
        require(value["stage"]=="dns" and value["status"] in {"pending","running"}
                and type(value["dns_wait_until"]) is int and 0<value["dns_wait_until"]<=value["updated_at"]+DNS_WAIT_SECONDS,
                "prazo DNS invalido")
    if "reason" in value:
        require(value["stage"] in {"http","runtime"} and value["status"]=="failed" and value["reason"]=="capacity","motivo invalido")
    return value


def start_record(target,stage,job,previous=None,*,verified_retry=False,now=None):
    require(stage in stages_for(target) and type(verified_retry) is bool,"etapa invalida")
    attempts=1
    if previous is not None:
        validate(previous,target)
        require(previous["status"] in {"pending","failed","review"},"publicacao em execucao ou concluida")
        require(previous["stage"]==stage,"etapa divergente; verificar evidencias")
        if previous["status"] in {"failed","review"}:
            if previous["status"]=="review":require(stage in {"runtime","http","ssl"},"mutacao DNS incerta exige revisao manual")
            require(verified_retry and previous["job"]!=job,"nova tentativa verificada obrigatoria")
            attempts=previous["attempts"]+1
        else:
            require(previous["job"]==job,"protocolo de publicacao divergente")
            attempts=previous["attempts"]
    value={"fingerprint":target.fingerprint,"stage":stage,"status":"running","job":job,
           "attempts":attempts,"updated_at":int(time.time() if now is None else now)}
    if previous is not None and previous["status"]=="pending" and "dns_wait_until" in previous:
        value["dns_wait_until"]=previous["dns_wait_until"]
    return validate(value,target)


def end_record(target,previous,job,stage,*,next_stage=None,safe_failure=False,wait_dns=False,reason=None,now=None):
    validate(previous,target)
    require(previous["status"]=="running" and previous["job"]==job and previous["stage"]==stage,
            "execucao de publicacao divergente")
    require(type(safe_failure) is bool and type(wait_dns) is bool,"falha invalida")
    require(reason is None or (reason=="capacity" and stage in {"http","runtime"} and safe_failure and not wait_dns and next_stage is None),"motivo invalido")
    result=dict(previous,updated_at=int(time.time() if now is None else now))
    if wait_dns:
        require(stage=="dns" and next_stage is None and not safe_failure,"espera DNS invalida")
        deadline=previous.get("dns_wait_until",result["updated_at"]+DNS_WAIT_SECONDS)
        if result["updated_at"]<deadline:
            result.update(status="pending",dns_wait_until=deadline)
            return validate(result,target)
        safe_failure=True
    result.pop("dns_wait_until",None)
    if next_stage is None:
        require(stage!="complete","conclusao exige verificacao")
        result["status"]="failed" if safe_failure else "review"
        if reason is not None:result["reason"]=reason
    else:
        require(not safe_failure and next_stage in stages_for(target),"transicao invalida")
        if stage=="complete":
            require(next_stage=="complete","estado final divergente")
        else:
            expected=successor(target,stage)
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

    def end(self,job,stage,*,next_stage=None,safe_failure=False,wait_dns=False,reason=None):
        with lock(self.state):
            value=end_record(self.target,self.read(),job,stage,next_stage=next_stage,safe_failure=safe_failure,wait_dns=wait_dns,reason=reason)
            journal(self.path,value)
            return value
