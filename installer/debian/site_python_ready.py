"""Root proof and sanitized capability metadata for Python enrollment.

No marker is created by routine publication or the code updater. A separately
authorized real QA smoke must complete before Python site registration is
enabled. Root checks the marker independently of the agent/UI.
"""
import hashlib,json,os,pwd,re,stat,tempfile
from pathlib import Path
from site_hosting_transaction import require,directory,journal,sync_directory
from site_sftp_store import read_bytes
from site_publication_journal import JOB
from release_compatibility import APP,compatible_pair
from site_python_qa_smoke import REPORTS,MINIMUM,FLAGS,schema_proof,preflight,verify_under_locks
from prepare_python_site import packages
from site_dependency_maintenance import queue_idle
from site_specs import SiteSpec
from site_python import PythonSite
from provision_site_account import read_manifest,manifest_path,state_lock

READY=Path('/var/lib/vps-control-hosting/python-ready.json')
METADATA=Path('/var/lib/vps-control-hosting-worker/python-ready.json')


def smoke_report(report_id,*,reports=REPORTS):
    require(isinstance(report_id,str) and JOB.fullmatch(report_id),'relatorio Python invalido')
    directory(reports,private=True);folder=Path(reports)/report_id;directory(folder,private=True)
    raw=read_bytes(folder/'report.json',0o600,8192);value=json.loads(raw)
    require(isinstance(value,dict) and set(value)=={'version','status','build','flags','fixtures'}
            and type(value['version']) is int and value['version']==1 and value['status']=='done'
            and isinstance(value['build'],str) and re.fullmatch(r'[0-9]{6}',value['build'])
            and int(value['build'])>=MINIMUM and isinstance(value['flags'],dict) and set(value['flags'])==FLAGS
            and all(v is True for v in value['flags'].values()),'ensaio Python incompleto')
    fixtures=value['fixtures'];require(isinstance(fixtures,list) and len(fixtures)==2,'fixtures divergentes')
    from site_python_runtime import UNITS,ENV_ROOT
    seen=set();slugs=set();names=set()
    for record in fixtures:
        require(isinstance(record,dict) and set(record)=={'slug','domain','runtime'}
                and isinstance(record['slug'],str) and re.fullmatch(r'pyqa[0-9a-f]{8}',record['slug'])
                and isinstance(record['domain'],str) and re.fullmatch(r'pyqa[0-9a-f]{12}\.test',record['domain'])
                and record['runtime'] in ('python-wsgi','python-asgi'),'fixture Python invalida')
        site=SiteSpec(record['slug'],record['domain'],local=True)
        require(site.slug not in slugs and site.domain not in names,'fixtures Python duplicadas')
        seen.add(record['runtime']);slugs.add(site.slug);names.add(site.domain)
        account=read_manifest(manifest_path(site.slug));app=PythonSite(site,record['runtime'].removeprefix('python-'),'main:app')
        require(account['slug']==site.slug and account['domain']==site.domain and account['status']=='retired'
                and not any(os.path.lexists(p) for p in (Path(site.root).parent,Path(app.socket),
                    UNITS/(app.name+'.service'),UNITS/(app.name+'.socket'),ENV_ROOT/(site.slug+'.env'))),
                'fixture Python ainda ativa')
    require(seen=={'python-wsgi','python-asgi'},'protocolos nao comprovados')
    return value,hashlib.sha256(raw).hexdigest()


def prerequisites():
    pair=compatible_pair(MINIMUM);packages();schema_proof()
    from panel_release import digest
    require(digest(Path('/opt/vps-control/agent/server.py'))==digest(APP/'agent/src/server.py'),
            'agente ativo diverge da release')
    return pair


def check(*,path=READY,reports=REPORTS):
    path=Path(path)
    if not os.path.lexists(path):return False
    directory(path.parent,private=True)
    value=json.loads(read_bytes(path,0o600,4096))
    require(isinstance(value,dict) and set(value)=={'version','report','sha256','build'}
            and type(value['version']) is int and value['version']==1,'aprovacao Python invalida')
    report,checksum=smoke_report(value['report'],reports=reports)
    require(value['sha256']==checksum and value['build']==report['build'],'relatorio Python mudou')
    pair=prerequisites();require(int(report['build'])<=pair['active'],'relatorio Python futuro')
    return True


def publish(path=METADATA):
    agent=pwd.getpwnam('vps-control-agent');path=Path(path);info=path.parent.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==agent.pw_gid
            and stat.S_IMODE(info.st_mode)==0o750,'estado hosting inseguro')
    body=b'{"version":1,"python_ready":true}\n'
    if os.path.lexists(path):
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:
            old=os.fstat(fd)
            require(stat.S_ISREG(old.st_mode) and old.st_uid==0 and old.st_gid==agent.pw_gid and old.st_nlink==1
                    and stat.S_IMODE(old.st_mode)==0o640 and old.st_size==len(body)
                    and os.read(fd,len(body)+1)==body,'metadata Python divergente')
        finally:os.close(fd)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.python-ready-',delete=False) as output:
            temporary=Path(output.name);os.fchown(output.fileno(),0,agent.pw_gid);os.fchmod(output.fileno(),0o640)
            output.write(body);output.flush();os.fsync(output.fileno())
        os.replace(temporary,path);sync_directory(path.parent)
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
    return True


def verify_and_enable(job,*,confirm=False,snapshot_confirmed=False):
    """Called under the component worker's exclusive panel/install locks."""
    preflight(job,confirm=confirm,snapshot_confirmed=snapshot_confirmed)
    account=state_lock()
    try:
        if os.path.lexists(READY):
            require(check() and publish(),'aprovacao Python anterior divergente')
        else:
            require(verify_under_locks(job,confirm=confirm,snapshot_confirmed=snapshot_confirmed)==job,
                    'ensaio Python nao confirmado')
            queue_idle(job);report,checksum=smoke_report(job);pair=prerequisites()
            require(int(report['build'])==pair['active'],'ensaio deve usar release ativa')
            journal(READY,{'version':1,'report':job,'sha256':checksum,'build':report['build']},initial=True)
            require(check() and publish(),'metadata Python divergente')
        return {'status':'done','python_ready':True}
    finally:os.close(account)
