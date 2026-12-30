"""Diagnose a component review barrier without exposing private diagnostics.

Only an explicitly confirmed, exact proof of a pre-mutation failure may clear
the global marker. An incomplete APT transaction, fixture or service drift
requires separate recovery; this module never removes packages or accounts.
"""
import hashlib,json,os,re,stat,time
from pathlib import Path
from site_hosting_transaction import require,directory,journal,sync_directory
from site_dependency_maintenance import (STATE as APT_STATE,POLICY,installed,
    service_proof,queue_idle,fingerprint,admin_snapshot)
from release_compatibility import APP,compatible_pair,root_json
from site_sftp_qa_smoke import qa_boundary
from site_sftp_password_ready import REPORTS as SFTP_REPORTS
from site_python_qa_smoke import REPORTS as PYTHON_REPORTS
from site_sftp_identity import STATE as SFTP_STATE
from site_sftp_mixed_lifecycle import Runtime as SftpRuntime
from site_sftp_mixed_store import read_registry
from site_sftp_lifecycle import histories
from site_sftp_password_pam import POLICY as PAM_POLICY,verify_policy
from site_sftp_password_ingress import PRIVATE,PUBLIC
from cloudflare_ingress import read_key,openssl
from activate_hosting_site import hosting_budget,read_ips
from provision_site_account import state_lock
from site_publication_journal import JOB

STATE=Path('/var/lib/vps-control-component-worker')
MINIMUM=201
CAUSES={'no-block','before-mutation','job-history','apt-review','sftp-review','python-review',
        'sftp-bootstrap','sftp-active','package-state','policy','services','unknown'}
DIGEST=re.compile(r'[a-f0-9]{64}\Z')


def file_bytes(path,mode,limit=8192):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==mode and 0<info.st_size<=limit,'diario de revisao inseguro')
        data=os.read(fd,limit+1);require(len(data)==info.st_size,'diario alterado')
        return data,info
    finally:os.close(fd)


def marker(state=STATE):
    path=Path(state)/'needs-review';data,info=file_bytes(path,0o600,128)
    job=data.decode('ascii')
    require(JOB.fullmatch(job),'marcador de revisao invalido')
    return job,info


def all_done(folder,record,*,id_pattern):
    """Bound, exact root-owned history; never read raw logs or secrets."""
    if not os.path.lexists(folder):return []
    directory(folder,private=True);entries=list(folder.iterdir())
    require(len(entries)<=200,'historico exige revisao')
    rows=[]
    for entry in sorted(entries):
        require(id_pattern.fullmatch(entry.name),'historico de revisao divergente')
        directory(entry,private=True)
        doc=root_json(entry/record)
        require(doc.get('status')=='done','historico incompleto')
        rows.append((entry.name,fingerprint(doc)))
    return rows


def boundary(job):
    require(os.geteuid()==0 and Path(__file__).resolve().parent==APP/'installer/debian'
            and isinstance(job,str) and JOB.fullmatch(job),'release QA instalada obrigatoria')
    require(Path('/proc/1/comm').read_text().strip()=='systemd','systemd obrigatorio')
    queue_idle(job);return compatible_pair(MINIMUM)


def public(blocked,safe,cause,approval=None):
    require(type(blocked) is bool and type(safe) is bool and cause in CAUSES
            and ((safe and isinstance(approval,str) and DIGEST.fullmatch(approval)) or (not safe and approval is None)),
            'resultado de revisao invalido')
    return {'blocked':blocked,'safe':safe,'cause':cause,'approval':approval}


def inspect(job,*,state=STATE):
    """The panel receives only a fixed reason and optional approval digest."""
    pair=boundary(job);state=Path(state);directory(state)
    if not os.path.lexists(state/'needs-review'):return public(False,False,'no-block')
    try:
        blocked,info=marker(state)
        result,ri=file_bytes(state/(blocked+'.json'),0o644,8192)
        value=json.loads(result)
        require(isinstance(value,dict) and value.get('status') in ('running','review','prepared','sftp-ready','python-ready'),'resultado anterior divergente')
        logdir=state/(blocked+'.private');directory(logdir,private=True)
        # The old worker always wrote the plan before any masks or APT.
        # A nonempty logdir is not a recoverable pre-mutation proof.
        if any(logdir.iterdir()):return public(True,False,'job-history')
    except (OSError,ValueError,RuntimeError,UnicodeError):return public(True,False,'job-history')
    proofs={}
    try:proofs['apt']=all_done(APT_STATE,'transaction.json',id_pattern=DIGEST)
    except (OSError,ValueError,RuntimeError):return public(True,False,'apt-review')
    try:proofs['sftp']=all_done(SFTP_REPORTS,'report.json',id_pattern=JOB)
    except (OSError,ValueError,RuntimeError):return public(True,False,'sftp-review')
    try:proofs['python']=all_done(PYTHON_REPORTS,'report.json',id_pattern=JOB)
    except (OSError,ValueError,RuntimeError):return public(True,False,'python-review')
    if os.path.lexists(POLICY):return public(True,False,'policy')
    try:
        proofs['packages']=fingerprint(installed())
    except (OSError,ValueError,RuntimeError):return public(True,False,'package-state')
    except Exception:return public(True,False,'package-state')
    # A partial PAM bootstrap must never be adopted by clearing the marker.
    flags=[os.path.lexists(p) for p in (PAM_POLICY,PRIVATE,PUBLIC)]
    try:
        if any(flags):
            require(all(flags) and verify_policy(),'PAM incompleto')
            require(openssl('pkey','-pubout',input_data=read_key(PRIVATE,0o600))==read_key(PUBLIC,0o644),'ingresso divergente')
        proofs['pam']=flags
    except Exception:return public(True,False,'sftp-bootstrap')
    try:
        directory(SFTP_STATE,private=True)
        if os.path.lexists(SFTP_STATE/'transactions'):histories(SFTP_STATE)
        if read_registry(SFTP_STATE):return public(True,False,'sftp-active')
        SftpRuntime().verify([],{})
    except Exception:return public(True,False,'sftp-review')
    try:
        proofs['ssh']=admin_snapshot([])
        proofs['services']=service_proof()
        proofs['budget']=hosting_budget(read_ips())
    except Exception:return public(True,False,'services')
    material={'pair':pair,'job':blocked,'marker':[info.st_dev,info.st_ino,info.st_mtime_ns],
              'result':[ri.st_dev,ri.st_ino,hashlib.sha256(result).hexdigest()],
              'proofs':proofs}
    return public(True,True,'before-mutation',fingerprint(material))


def clear(job,approval,*,confirm=False,snapshot=False,state=STATE):
    require(confirm is True and snapshot is True and isinstance(approval,str) and DIGEST.fullmatch(approval),
            'confirmacao e snapshot obrigatorios')
    qa_boundary(True,review_only=True);state=Path(state);account=state_lock()
    try:
        plan=inspect(job,state=state)
        require(plan['safe'] is True and plan['approval']==approval,'prova de revisao mudou')
        blocked,info=marker(state)
        history=state/'review-history'
        if not os.path.lexists(history):history.mkdir(mode=0o700);sync_directory(state)
        directory(history,private=True)
        path=history/(blocked+'.'+job+'.json')
        record={'status':'preparing','blocked_job':blocked,'review_job':job,'approval':approval,'cause':plan['cause']}
        journal(path,record,initial=True)
        # Independently reprove the same marker and state before clearing.
        require(inspect(job,state=state)==plan,'prova de revisao mudou')
        again,current=marker(state)
        require(again==blocked and (current.st_dev,current.st_ino,current.st_mtime_ns)==(info.st_dev,info.st_ino,info.st_mtime_ns),
                'marcador de revisao mudou')
        (state/'needs-review').unlink();sync_directory(state)
        require(not os.path.lexists(state/'needs-review'),'marcador ainda presente')
        journal(path,{**record,'status':'done'})
        return {'status':'review-cleared'}
    finally:os.close(account)
