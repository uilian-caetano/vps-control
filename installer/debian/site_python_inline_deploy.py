"""Draft root orchestration for a small inline Python app.

No CLI or web/agent entrypoint here. A future caller must provide a real
administrator TOTP confirmation, recovery snapshot confirmation and exact
source SHA. Large uploads use separately reviewed private intake.
"""
import fcntl,hashlib,io,os,re,stat,zipfile,pwd
from pathlib import Path
from site_python_deploy_runtime import Runtime,MINIMUM
from site_python_deploy_transaction import apply,approval_digest
from site_python_code_swap import digest
from site_publication_inventory import load
from site_python_ready import check as python_ready
from site_sftp_qa_smoke import qa_boundary
from site_hosting_transaction import require,directory,journal,sync_directory
from site_hosting_tls_transaction import read_record
from site_publication_journal import JOB
from release_compatibility import compatible_pair,APP
from provision_site_account import state_lock
from activate_hosting_site import LOCK,STATE as HOSTING_STATE
from github_qa_deploy import QUEUE

STATE=HOSTING_STATE/'python-deploy'
SHA=re.compile(r'[a-f0-9]{64}\Z')
LIMIT=2048


def archive(source,checksum):
    if (not isinstance(source,bytes) or not 0<len(source)<=LIMIT or b'\0' in source
            or not isinstance(checksum,str) or not SHA.fullmatch(checksum)
            or hashlib.sha256(source).hexdigest()!=checksum):
        raise ValueError('fonte Python invalida')
    source.decode('utf-8',errors='strict')
    buffer=io.BytesIO()
    entry=zipfile.ZipInfo('application.py');entry.create_system=3;entry.external_attr=(stat.S_IFREG|0o600)<<16
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_STORED) as bundle:bundle.writestr(entry,source)
    return buffer.getvalue()


def queue_guard(job):
    require(isinstance(job,str) and JOB.fullmatch(job),'pedido Python invalido')
    directory(QUEUE.parent)
    info=QUEUE.lstat();user=pwd.getpwnam('vps-control-agent')
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==user.pw_uid and stat.S_IMODE(info.st_mode)==0o700,'fila Python invalida')
    for pattern in ('*.hosting-request','*.data-request','*.component-request','*.sftp-request','*.qa-request','*.request'):
        require(not any(p.name!=job+'.hosting-request' for p in QUEUE.glob(pattern)),'outra operacao pendente')


def private_child(parent,name):
    directory(parent,private=True);path=parent/name
    if not os.path.lexists(path):path.mkdir(mode=0o700);sync_directory(parent)
    directory(path,private=True)
    return path


def history(site):
    """Bound history; unknown or incomplete staging/transaction blocks another deployment."""
    root=private_child(HOSTING_STATE,'python-deploy');folder=private_child(root,site.slug)
    stages=private_child(folder,'staging');transactions=private_child(folder,'transactions')
    for part in (stages,transactions):
        files=list(part.iterdir());require(len(files)<8,'historico de codigo requer revisao')
        for item in files:
            require(re.fullmatch(r'[a-f0-9]{32}\.json',item.name),'historico Python divergente')
            value=read_record(item)
            require(value.get('status') in ('done','rolled_back'),'deploy Python anterior exige revisao')
    return stages,transactions


def deploy(slug,fingerprint,job,source,source_sha,*,confirm=False,snapshot_confirmed=False):
    require(confirm is True and snapshot_confirmed is True and os.geteuid()==0
            and Path(__file__).resolve().parent==APP/'installer/debian'
            and isinstance(fingerprint,str) and SHA.fullmatch(fingerprint)
            and isinstance(job,str) and JOB.fullmatch(job),'confirmacao root obrigatoria')
    raw=archive(source,source_sha);compact=job.replace('-','')
    qa_boundary(True)
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);account=None
    try:
        i=os.fstat(fd);require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and not i.st_mode&0o022,'trava insegura')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        queue_guard(job)
        pair=compatible_pair(MINIMUM);require(python_ready(),'Python nao homologado')
        target,status,occupied=load(slug)
        require(status=='active' and not target.site.local and target.fingerprint==fingerprint,'inventario Python divergente')
        runtime=Runtime(target,occupied,pair);runtime.exact(live=True)
        stages,transactions=history(target.site)
        stage=stages/(compact+'.json');record={'status':'preparing','slug':slug,'job':compact,'source_sha256':source_sha,'fingerprint':fingerprint}
        journal(stage,record,initial=True)
        try:
            result=runtime.cli('stage',compact,raw,protocol=runtime.app.protocol,fingerprint=fingerprint)
            require(set(result)=={'bundle_sha256','files','size'} and isinstance(result['bundle_sha256'],str)
                    and SHA.fullmatch(result['bundle_sha256']) and result['files']==2 and result['size']==len(source),'candidato Python divergente')
            parts=runtime.proof(compact)
            plan={'slug':slug,'job':compact,'site_fingerprint':fingerprint,'previous_parts':parts['previous'],'candidate_parts':parts['candidate'],
                  'previous':digest(parts['previous']),'candidate':digest(parts['candidate'])}
            plan['approval']=approval_digest(plan)
            if plan['previous']==plan['candidate']:
                require(runtime.verify(plan,plan['previous']),'codigo anterior nao comprovado')
                journal(stage,{**record,'status':'done','approval':plan['approval']})
                return {'status':'done','code':plan['previous']}
            journal(stage,{**record,'status':'staged','bundle':result['bundle_sha256'],'approval':plan['approval']})
            result=apply(plan,transactions,runtime,confirm=True)
            journal(stage,{**record,'status':'done','approval':plan['approval']})
            return result
        except BaseException:
            prior=transactions/(compact+'.json')
            status='review'
            if os.path.lexists(prior):
                try:
                    if read_record(prior).get('status')=='rolled_back':status='rolled_back'
                except (OSError,RuntimeError,ValueError):pass
            journal(stage,{**record,'status':status})
            if status=='rolled_back':return {'status':'rolled_back'}
            raise
    finally:
        if account is not None:os.close(account)
        os.close(fd)
