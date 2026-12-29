"""Loopback password feature gate: approved root smoke + compatible rollback.

No approval marker is written by the code-only updater. A separately
confirmed QA maintenance operation is required after real root smoke.
External SFTP is never authorized here.
"""
import argparse,hashlib,json,os,pwd,re,fcntl,stat,tempfile
from pathlib import Path
from site_hosting_transaction import directory,require,journal,sync_directory
from site_sftp_store import read_bytes
from site_publication_journal import JOB
from site_sftp_identity import STATE
from site_sftp_password_pam import verify_policy
from site_sftp_password_ingress import PRIVATE,PUBLIC
from cloudflare_ingress import read_key,openssl
from release_compatibility import compatible_pair

REPORTS=Path("/var/lib/vps-control-sftp-password-smoke")
READY=STATE/"password-ready.json"
METADATA=Path("/var/lib/vps-control-sftp-worker/registry.json")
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


def publish_empty_ready(path=METADATA):
    """Publish only the proved empty inventory, readable by the agent.

    Called after the real smoke and root approval under both lifecycle locks.
    Do not copy a password hash, report ID or private key to agent metadata.
    """
    agent=pwd.getpwnam("vps-control-agent");path=Path(path)
    info=path.parent.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==agent.pw_gid
            and stat.S_IMODE(info.st_mode)==0o750,"estado SFTP inseguro")
    if os.path.lexists(path):
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:
            old=os.fstat(fd)
            require(stat.S_ISREG(old.st_mode) and old.st_uid==0 and old.st_gid==agent.pw_gid
                    and old.st_nlink==1 and stat.S_IMODE(old.st_mode)==0o640 and 0<old.st_size<=32768,
                    "metadata SFTP insegura")
            with os.fdopen(fd,"rb",closefd=False) as body:value=json.load(body)
            require(isinstance(value,dict) and value.get("status") in {"ready","review"}
                    and value.get("records")==[] and set(value)<={"status","records","password_ready"},
                    "metadata SFTP exige revisao")
        finally:os.close(fd)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".registry-",delete=False) as body:
            temporary=Path(body.name)
            os.fchown(body.fileno(),0,agent.pw_gid);os.fchmod(body.fileno(),0o640)
            body.write(b'{"status":"ready","password_ready":true,"records":[]}\n')
            body.flush();os.fsync(body.fileno())
        os.replace(temporary,path);sync_directory(path.parent)
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
    return True


def approve_locked(report_id,*,confirm=False,own_job=None):
    """Internal root maintenance adapter; caller holds both lifecycle locks."""
    require(confirm is True and os.geteuid()==0,"confirmacao root obrigatoria")
    from site_sftp_mixed_store import read_registry
    from site_sftp_mixed_lifecycle import Runtime
    from site_sftp_lifecycle import histories
    from github_qa_deploy import pending_jobs
    def quiet():
        if own_job is None:require(not pending_jobs(),"operacoes pendentes")
        else:
            from site_dependency_maintenance import queue_idle
            require(own_job==report_id,"protocolo de aprovacao divergente")
            queue_idle(own_job)
    quiet()
    histories(STATE);require(read_registry(STATE)==[],"ensaio exige acessos retirados")
    Runtime().verify([],{});pair=prerequisites()
    result,digest=smoke_report(report_id)
    require(int(result["build"])==pair["active"],"ensaio deve usar release ativa")
    quiet()
    value={"version":1,"report":report_id,"sha256":digest,"build":result["build"]}
    if os.path.lexists(READY):
        require(json.loads(read_bytes(READY,0o600,4096))==value,"aprovacao existente divergente")
    else:journal(READY,value,initial=True)
    require(check(),"aprovacao SFTP divergente")
    return publish_empty_ready()


def approve(report_id,*,confirm=False):
    """Root confirms the completed actual QA smoke; no routine worker access."""
    require(confirm is True and os.geteuid()==0,"confirmacao root obrigatoria")
    from site_sftp_qa_smoke import qa_boundary
    qa_boundary(confirm)
    from activate_hosting_site import LOCK
    from provision_site_account import state_lock
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    account=None
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        return approve_locked(report_id,confirm=True)
    finally:
        if account is not None:os.close(account)
        os.close(fd)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("approve",))
    parser.add_argument("report")
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    try:
        approve(args.report,confirm=args.confirm)
        print("OK ensaio SFTP aprovado; senha disponivel no painel, somente loopback.")
    except (OSError,RuntimeError,ValueError,KeyError):
        raise SystemExit("FALHA: aprovacao exige revisao; nenhum acesso externo autorizado.") from None
