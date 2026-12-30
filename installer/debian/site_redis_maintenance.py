"""Root Redis plan/approval adapter. No agent or panel route in this release."""
import fcntl,hashlib,json,os,pwd,re,stat
from pathlib import Path
from site_publication_inventory import load
from site_optional_database_plan import REDIS_MEMORY,RedisPlan
from site_optional_database_budget import OptionalBudget
from site_optional_database_inventory import record_for,STATE,CONFIG,UNITS,RUN,require_unassigned,verify_redis
from site_redis_lifecycle import Runtime,activate,deactivate,HISTORY
from site_hosting_transaction import require,journal
from site_hosting_tls_transaction import read_record
from site_python_inline_deploy import queue_guard
from site_sftp_qa_smoke import qa_boundary
from component_review import STATE as COMPONENT_STATE
from release_compatibility import compatible_pair,APP
from provision_site_account import state_lock,read_manifest,manifest_path,verify
from activate_hosting_site import LOCK,hosting_capacity_inventory,read_ips
from hosting_runtime import mixed_capacity,available_memory,total_memory
from site_publication_journal import JOB

MINIMUM=214
SHA=re.compile(r'[a-f0-9]{64}\Z')

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()

def pressure():
    line=Path('/proc/pressure/memory').read_text().splitlines()[0]
    match=re.fullmatch(r'some avg10=([0-9.]+) avg60=[0-9.]+ avg300=[0-9.]+ total=[0-9]+',line)
    require(match is not None,'pressao de memoria inconclusiva')
    return float(match.group(1))

def capacity(workers,limits,optional,*,available=available_memory,total=total_memory,read_pressure=pressure):
    avail,total_kib=available(),total()
    require(type(optional) is OptionalBudget,'reservas opcionais nao comprovadas separadamente')
    result=optional.authorize(component='redis',total=total_kib//1024,available=avail//1024,
                              pressure=read_pressure(),hosting_reserved=64*workers+sum(limits))
    require(result['allowed'],'memoria insuficiente para cache Redis')
    mixed_capacity(avail,workers,limits,optional_mib=optional.prospective('redis','activate').total)
    return True

def material(slug,fingerprint,action,pair,*,runtime=None):
    require(action in ('activate','deactivate') and isinstance(fingerprint,str) and SHA.fullmatch(fingerprint),'pedido Redis invalido')
    runtime=runtime or Runtime();target,status,_=load(slug)
    require(status=='active' and not target.site.local and target.fingerprint==fingerprint,'site ativo divergente')
    account=read_manifest(manifest_path(slug));verify(target.site,account);user=pwd.getpwnam(target.site.user)
    identity=(user.pw_uid,user.pw_gid)
    require(identity[0]==account['uid'] and user.pw_uid>0 and user.pw_gid>0,'identidade Redis divergente')
    plan=RedisPlan(target.site);before=runtime.preflight(target,identity,plan)
    workers,limits,optional=hosting_capacity_inventory(read_ips())
    if action=='activate':
        from site_redis_ready import check
        require(check(),'Redis ainda nao homologado')
        require_unassigned(slug);capacity(workers,limits,optional)
    else:
        require(optional.redis_mib>=REDIS_MEMORY and runtime.verify(target,identity,record_for(target,identity),CONFIG,UNITS,RUN)==REDIS_MEMORY,'cache Redis nao comprovado')
        require(read_record(STATE/(slug+'.json'))==record_for(target,identity),'registro Redis divergente')
    # Prove stable configured limits, not a transient MemAvailable reading;
    # capacity and pressure are independently checked again at apply time.
    result={'action':action,'fingerprint':fingerprint,'site':record_for(target,identity),'release':pair,
            'workers':workers,'python_limits':limits,'optional_mib':optional.total,'redis_mib':optional.redis_mib,'mariadb_mib':optional.mariadb_mib,'services':before}
    return result,target,identity

def projection(value):
    return {'action':value['action'],'site':value['site']['slug'],'fingerprint':value['fingerprint'],'memory_mib':REDIS_MEMORY,
            'volatile':True,'approval':digest(value)}

def locked(job,fn,*,mutating=False):
    require(os.geteuid()==0 and Path(__file__).resolve().parent==APP/'installer/debian'
            and isinstance(job,str) and JOB.fullmatch(job),'release QA instalada obrigatoria')
    qa_boundary(True,review_only=not mutating)
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);account=None
    try:
        i=os.fstat(fd);require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and not i.st_mode&0o022,'trava insegura')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock();queue_guard(job)
        pair=compatible_pair(MINIMUM)
        if mutating:require(not os.path.lexists(COMPONENT_STATE/'needs-review'),'manutencao anterior exige revisao')
        return fn(pair)
    finally:
        if account is not None:os.close(account)
        os.close(fd)

def plan(slug,fingerprint,action,job):
    return locked(job,lambda pair:projection(material(slug,fingerprint,action,pair)[0]))

def apply(slug,fingerprint,action,job,approved,*,confirm=False,snapshot=False):
    require(confirm is True and snapshot is True and isinstance(approved,str) and SHA.fullmatch(approved),'confirmacao Redis obrigatoria')
    compact=job.replace('-','')
    def operation(pair):
        value,target,identity=material(slug,fingerprint,action,pair)
        require(digest(value)==approved,'plano Redis mudou')
        result=(activate if action=='activate' else deactivate)(target,identity,compact,confirm=True)
        try:
            workers,limits,optional=hosting_capacity_inventory(read_ips())
            previous=OptionalBudget(value['redis_mib'],value['mariadb_mib'])
            require((workers,limits)==(value['workers'],value['python_limits'])
                    and previous.proof(optional,'redis',action),'reserva apos Redis divergente')
            return result
        except BaseException:
            path=HISTORY/(compact+'.json');record=read_record(path)
            require(record['status']=='done' and record['site']['slug']==slug,'historico Redis divergente')
            journal(path,{**record,'status':'review'})
            raise
    return locked(job,operation,mutating=True)
