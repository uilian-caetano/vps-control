"""One verified site publication stage per invocation; no unbounded worker job."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_publication_plan import stages_for,successor
from site_publication_journal import PublicationJournal,JOB
from site_publication_inventory import inspect,load
from site_hosting_transaction import require

FAILURES=(OSError,ValueError,RuntimeError,subprocess.SubprocessError)
FINGERPRINT=re.compile(r"[0-9a-f]{64}\Z")


class SafeStageFailure(RuntimeError):
    """Independent evidence proves this stage may be retried."""


class SafeCapacityFailure(SafeStageFailure):
    """Verified preflight declined HTTP for memory headroom."""


def same_target(slug,fingerprint):
    target,observed=inspect(slug)
    require(target.fingerprint==fingerprint,"inventario mudou apos autorizacao")
    return target,observed


def step(slug,fingerprint,job,*,retry=False,inspector=inspect,journal_factory=PublicationJournal,action=None,
         retry_check=None,wait_check=None):
    """Drive at most one stage. A journal pending checkpoint keeps one job;
    an explicitly authorized retry receives a fresh job and independent proof.
    Unknown side effects are never automatically retried.
    """
    require(isinstance(fingerprint,str) and FINGERPRINT.fullmatch(fingerprint)
            and isinstance(job,str) and JOB.fullmatch(job) and type(retry) is bool,"requisicao invalida")
    def observe():
        target,observed=inspector(slug)
        require(target.fingerprint==fingerprint and observed in stages_for(target),"identidade mudou")
        return target,observed
    target,observed=observe();stages=stages_for(target);store=journal_factory(target);previous=store.read()
    verified_retry=False
    if previous is None:
        require(not retry,"nao existe tentativa anterior")
        stage=observed
    else:
        stage=previous["stage"]
        if previous["status"]=="done":
            require(observed=="complete" and not retry,"publicacao concluida exige revisao independente")
            return previous
        if previous["status"] in {"failed","review"}:
            require(retry and job!=previous["job"],"nova tentativa autorizada obrigatoria")
            if previous["status"]=="review":
                require(stage in {"runtime","http","ssl"},"mutacao incerta requer revisao manual")
                verified_retry=(retry_check or safe_retry)(target,stage)
            else:
                verified_retry=(stages.index(observed)>stages.index(stage) or (retry_check or safe_retry)(target,stage))
            require(verified_retry,"etapa anterior ainda exige revisao")
        else:
            require(previous["status"]=="pending" and previous["job"]==job and not retry,
                    "etapa anterior interrompida ou incerta")
    require(stages.index(observed)>=stages.index(stage),"evidencias anteriores deixaram de ser validas")
    if action is None and target.runtime!="php" and stage in {"reserve","runtime"}:
        # The real root executor, not the UI or agent metadata, authorizes
        # first-time Python account/runtime preparation.
        from site_python_ready import check as python_ready
        require(python_ready(),"Python ainda nao homologado na VPS")
    store.begin(stage,job,verified_retry=verified_retry)
    nxt=successor(target,stage)
    # Re-observe after claiming this stage so a changed inventory fails closed.
    try:
        _,observed=observe()
        require(stages.index(observed)>=stages.index(stage),"evidencias regrediram")
        if observed==stage and stage!="complete":
            if stage=="dns" and previous is not None and "dns_wait_until" in previous:
                (wait_check or verify_dns_wait)(target)
            else:(action or execute)(target,stage,verified_retry=verified_retry)
            _,observed=observe()
        if stages.index(observed)<stages.index(nxt):
            # Only DNS propagation lag after the API returned confirmed success
            # is known to be safe; no blind retry of uncertain API writes.
            return store.end(job,stage,wait_dns=stage=="dns" and observed=="dns")
        return store.end(job,stage,next_stage=nxt)
    except SafeCapacityFailure:
        return store.end(job,stage,safe_failure=True,reason="capacity")
    except SafeStageFailure:
        return store.end(job,stage,safe_failure=True)
    except FAILURES:
        return store.end(job,stage,safe_failure=False)


def verify_dns_wait(target):
    """Propagation is read-only after the provider has confirmed creation."""
    import site_cloudflare_admin as dns
    value=dns.execute(target.site.slug,False,expected_fingerprint=target.fingerprint)
    require(value["domains"]==sorted(target.names) and value["missing"]==[] and value["written"] is False,
            "DNS mudou durante propagacao; revisao")


def rollback_record(candidate):
    from site_hosting_transaction import digest
    slug=candidate["slug"]
    return {"slug":slug,"domains":candidate["domains"],"status":"rolled_back",
            "files":{key:digest(body.encode("ascii")) for key,body in candidate["files"].items()},
            "enabled":"etc/nginx/sites-enabled/vps-site-"+slug+".conf"}


def http_rollback(target,*,archive=False):
    """Prove a clean HTTP boundary; preserve exact rolled-back evidence.

    No config, service, account, DNS or site file is changed here. Only a
    previously rolled-back record may be moved to a root-private history
    directory. Holds the same lock as the activation adapter.
    """
    import fcntl
    import activate_hosting_site as hosting
    from site_hosting_plan import plan,match_http_plan
    from site_hosting_tls_transaction import read_record
    from site_hosting_transaction import directory,lock,sync_directory
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd);require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        current,state,occupied=load(target.site.slug)
        require(current==target and state=="reserved" and not target.site.local,"inventario diverge do rollback")
        site=target.site;names=list(target.names)
        hosting.verify_account(site);hosting.services();hosting.syntax();hosting.runtime_conflicts(site,names)
        ips=hosting.read_ips();answers=hosting.dns_answers(site,names)
        candidate=plan(site,names,ips,answers,occupied)
        expected=rollback_record(candidate)
        require(all(not os.path.lexists("/"+name) for name in [*expected["files"],expected["enabled"]])
                and not os.path.lexists(site.socket),"rollback HTTP incompleto")
        directory(hosting.STATE,private=True)
        with lock(hosting.STATE):
            record=hosting.STATE/(site.slug+".json")
            if not os.path.lexists(record):return True
            match_http_plan(site,names,ips,answers,occupied,read_record(record),status="rolled_back")
            if archive:
                history=hosting.STATE/"rollback-history";history.mkdir(mode=0o700,exist_ok=True)
                directory(history,private=True)
                destination=history/(site.slug+".http."+secrets.token_hex(12)+".json")
                require(not os.path.lexists(destination),"historico ocupado")
                os.rename(record,destination);sync_directory(history);sync_directory(hosting.STATE)
            return True
    finally:os.close(fd)


def tls_retry_boundary(target):
    """Inspect validates old HTTP configuration and exact rollback/backup.
    An active TLS journal with an expired certificate is not a new issuance.
    """
    import activate_hosting_site as hosting
    from site_hosting_tls_transaction import read_record
    current,observed=inspect(target.site.slug)
    require(current==target and observed=="ssl","limite TLS de tentativa nao comprovado")
    path=hosting.STATE/("tls-"+target.site.slug+".json")
    if os.path.lexists(path):
        require(read_record(path).get("status") in {"rolled_back","rolled_back_certificate"},"emissao TLS incerta")
    return True


def runtime_retry_boundary(target):
    from site_python_runtime import STATE
    current,observed=inspect(target.site.slug)
    require(target.runtime!="php" and current==target and observed=="runtime","limite de runtime nao comprovado")
    # inspect() already refuses partial preparation, unverified units and
    # records other than a clean rollback or absent boundary.
    return True


def python_http_rollback(target):
    import fcntl
    import activate_hosting_site as hosting
    from activate_python_http import verify_runtime,syntax,conflict
    from site_python_runtime import app_for
    from site_python_publication import plan
    from site_python_http_transaction import record_for
    from site_hosting_tls_transaction import read_record
    from site_hosting_transaction import directory,lock
    from activate_hosting_tls import contact
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd);require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        current,state,occupied=load(target.site.slug)
        require(current==target and state=="reserved" and not target.site.local,"inventario diverge do rollback Python")
        verify_runtime(target);hosting.services();syntax();conflict(target)
        app=app_for(target);ips=hosting.read_ips();answers=hosting.dns_answers(target.site,list(target.names))
        candidate=plan(app,list(target.names),ips,answers,occupied,contact=contact())
        expected=record_for(target,candidate,"rolled_back")
        slug=target.site.slug
        require(not any(os.path.lexists(path) for path in (
            Path("/")/candidate["nginx_file"],Path("/")/expected["enabled"],
            hosting.STATE/("tls-"+slug+".json"),hosting.STATE/("tls-"+slug+"-http.conf"))),
            "rollback HTTP Python incompleto")
        directory(hosting.STATE,private=True)
        with lock(hosting.STATE):
            marker=hosting.STATE/(slug+".json")
            if os.path.lexists(marker):require(read_record(marker)==expected,"diario HTTP Python divergente")
            return True
    finally:os.close(fd)


def safe_retry(target,stage):
    # DNS only becomes failed after a read-only preflight or confirmed API
    # response with resolver lag. HTTP requires exact clean rollback proof.
    if stage=="dns":return True
    if stage=="runtime":return runtime_retry_boundary(target)
    if stage=="http":return http_rollback(target) if target.runtime=="php" else python_http_rollback(target)
    if stage=="ssl":return tls_retry_boundary(target)
    return False


def execute(target,stage,*,verified_retry=False):
    import activate_hosting_site as hosting
    import fcntl
    slug=target.site.slug
    same_target(slug,target.fingerprint)
    if stage=="reserve":
        import bind_site_inventory as inventory
        fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        try:
            info=os.fstat(fd);require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            same_target(slug,target.fingerprint)
            inventory.reserve(inventory.DATABASE,slug)
        finally:os.close(fd)
    elif stage=="runtime":
        from site_python_runtime import activate_selected_runtime,STATE
        from hosting_runtime import CapacityError
        try:activate_selected_runtime(slug,target.fingerprint,confirm=True,
                                      retry=verified_retry and os.path.lexists(STATE/(slug+".json")))
        except FAILURES as error:
            try:verified=runtime_retry_boundary(target)
            except FAILURES:raise error
            if verified and isinstance(error,CapacityError):raise SafeCapacityFailure("capacidade insuficiente") from None
            if verified:raise SafeStageFailure("limite de runtime comprovado") from None
            raise
    elif stage=="dns":
        import site_cloudflare_admin as dns
        try:dns.execute(slug,False,expected_fingerprint=target.fingerprint)
        except FAILURES:raise SafeStageFailure("preflight DNS recusado, nenhum registro alterado") from None
        dns.execute(slug,True,expected_fingerprint=target.fingerprint)
        # Bounded independent resolver wait, no additional writes.
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            _,observed=same_target(slug,target.fingerprint)
            if observed!="dns":break
            time.sleep(1)
    elif stage=="http":
        from hosting_runtime import CapacityError
        if target.runtime=="php":
            if verified_retry:http_rollback(target,archive=True)
            invoke=lambda:hosting.enable(slug,expected_fingerprint=target.fingerprint)
            rollback=lambda:http_rollback(target)
        else:
            from activate_python_http import enable
            if verified_retry:python_http_rollback(target)
            invoke=lambda:enable(slug,target.fingerprint,confirm=True,
                                 retry=verified_retry and os.path.lexists(hosting.STATE/(slug+".json")))
            rollback=lambda:python_http_rollback(target)
        try:invoke()
        except FAILURES as error:
            try:verified=rollback()
            except FAILURES:raise error
            if verified and isinstance(error,CapacityError):raise SafeCapacityFailure("capacidade insuficiente") from None
            if verified:raise SafeStageFailure("rollback HTTP comprovado") from None
            raise
    elif stage=="ssl":
        if target.runtime=="php":
            from activate_hosting_tls import activate
            invoke=lambda:activate(slug,expected_fingerprint=target.fingerprint,retry=verified_retry)
        else:
            from activate_python_tls import activate
            invoke=lambda:activate(slug,target.fingerprint,confirm=True,retry=verified_retry)
        try:invoke()
        except FAILURES as error:
            try:verified=tls_retry_boundary(target)
            except FAILURES:raise error
            if verified:raise SafeStageFailure("rollback TLS comprovado") from None
            raise
    else:raise ValueError("etapa desconhecida")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("slug");parser.add_argument("fingerprint");parser.add_argument("job")
    parser.add_argument("--retry",action="store_true");parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    if not args.confirm or os.geteuid()!=0:parser.error("confirmacao root obrigatoria")
    try:
        # The protocol returns only a bounded status/step, never adapter output.
        with open(os.devnull,"w") as sink,contextlib.redirect_stdout(sink):
            value=step(args.slug,args.fingerprint,args.job,retry=args.retry)
        print(json.dumps({"stage":value["stage"]+"-capacity" if value.get("reason")=="capacity" else ("dns-wait" if "dns_wait_until" in value else value["stage"]),"status":value["status"]},separators=(",",":")))
    except FAILURES:
        sys.exit("FALHA: publicacao recusada; revisar estado")


if __name__=="__main__":main()
