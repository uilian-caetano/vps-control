"""Loopback password feature gate: approved root smoke + compatible rollback.

No approval marker is written by the code-only updater. A separately
confirmed QA maintenance operation is required after real root smoke.
External SFTP is never authorized here.
"""
import hashlib,json,os,re,fcntl,stat
from pathlib import Path
from site_hosting_transaction import directory,require,journal
from site_sftp_store import read_bytes
from site_publication_journal import JOB
from site_sftp_identity import STATE
from site_sftp_password_pam import verify_policy
from site_sftp_password_ingress import PRIVATE,PUBLIC
from cloudflare_ingress import read_key,openssl
from release_compatibility import compatible_pair

REPORTS=Path("/var/lib/vps-control-sftp-password-smoke")
READY=STATE/"password-ready.json"
MINIMUM=195
FLAGS={"password_login","key_login","upload_download","isolation","wrong_password_denied",
       "fallback_denied","switch","revocation","shell_denied","admin_unchanged","fixtures_retired"}


def smoke_report(report_id,*,reports=REPORTS):
    require(isinstance(report_id,str) and JOB.fullmatch(report_id),"relatorio QA invalido")
    reports=Path(reports);directory(reports,private=True);folder=reports/report_id;directory(folder,private=True)
    require(not os.path.lexists(folder/"fixture.sqlite3"),"fixture QA ainda presente")
    raw=read_bytes(folder/"report.json",0o600,8192)
    value=json.loads(raw)
    require(isinstance(value,dict) and set(value)=={"version","status","build","flags"}
            and type(value["version"]) is int and value["version"]==1 and value["status"]=="done"
            and isinstance(value["build"],str) and re.fullmatch("[0-9]{6}",value["build"])
            and int(value["build"])>=MINIMUM and isinstance(value["flags"],dict)
            and set(value["flags"])==FLAGS and all(v is True for v in value["flags"].values()),
            "ensaio SFTP senha nao homologado")
    return value,hashlib.sha256(raw).hexdigest()


def prerequisites():
    pair=compatible_pair(MINIMUM);verify_policy()
    from panel_release import digest
    from release_compatibility import APP
    require(digest(Path('/opt/vps-control/agent/server.py'))==digest(APP/'agent/src/server.py'),
            'agente ativo diverge da release')
    private=read_key(PRIVATE,0o600);public=read_key(PUBLIC,0o644)
    require(openssl("pkey","-pubout",input_data=private)==public,"ingresso SFTP divergente")
    return pair


def check(*,path=READY,reports=REPORTS):
    """Read-only; missing/invalid proof is never treated as authorization."""
    path=Path(path)
    if not os.path.lexists(path):return False
    directory(path.parent,private=True)
    value=json.loads(read_bytes(path,0o600,4096))
    require(isinstance(value,dict) and set(value)=={"version","report","sha256","build"}
            and type(value["version"]) is int and value["version"]==1,"aprovacao SFTP invalida")
    result,digest=smoke_report(value["report"],reports=reports)
    require(value["sha256"]==digest and value["build"]==result["build"],"relatorio QA mudou")
    pair=prerequisites()
    require(int(result["build"])<=pair["active"],"relatorio de build futura")
    return True


def approve(report_id,*,confirm=False):
    """Not wired to the worker. Root confirms the completed actual QA smoke."""
    require(confirm is True and os.geteuid()==0,"confirmacao root obrigatoria")
    from site_sftp_mixed_store import read_registry
    from site_sftp_mixed_lifecycle import Runtime
    from site_sftp_lifecycle import histories
    from github_qa_deploy import pending_jobs
    from activate_hosting_site import LOCK
    from provision_site_account import state_lock
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    account=None
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        require(not pending_jobs(),"operacoes pendentes")
        histories(STATE);require(read_registry(STATE)==[],"ensaio exige acessos retirados")
        Runtime().verify([],{});pair=prerequisites()
        result,digest=smoke_report(report_id)
        require(int(result["build"])==pair["active"],"ensaio deve usar release ativa")
        require(not os.path.lexists(READY) and not pending_jobs(),"aprovacao existente ou operacao pendente")
        journal(READY,{"version":1,"report":report_id,"sha256":digest,"build":result["build"]},initial=True)
        return check()
    finally:
        if account is not None:os.close(account)
        os.close(fd)
