"""Root-only opt-in MariaDB tenant creation; no panel endpoint yet.

A shared host must already be completely verified. DDL may make a database
immediately writable by the site's UID, so there is NO automatic DROP on a
failed/uncertain result. Preserve persistent data and block further work for
administrative review. Caller provides exact fresh approval and real snapshot.
"""
import hashlib,json,os,pwd,re,subprocess
from pathlib import Path
from contextlib import closing
from site_mariadb_runtime import ROOT,HOST,TENANTS,verified_host,verify_managed,all_objects,_rows,ENV
from site_mariadb_deadline import timeout as bounded_timeout,guard as budget_guard
from site_mariadb_contract import tenant_queries,verify_tenant
from site_mariadb_inventory import tenant_record,expected_sets,verify_inventory,digest
from site_optional_database_plan import MariaDBPlan,MARIADB_MEMORY,MARIADB_SOCKET
from site_hosting_transaction import require,directory,journal,sync_directory
from site_hosting_tls_transaction import read_record
from site_publication_inventory import load
from provision_site_account import read_manifest,manifest_path,verify
from site_dependency_maintenance import service_proof
from site_redis_maintenance import locked
from site_publication_journal import JOB

SHA=re.compile(r'[a-f0-9]{64}\Z')
HISTORY=ROOT.parent/'mariadb-tenant-history'

def material(target,identity,pair,base,records,schemas,accounts,services):
    row=tenant_record(target,identity)
    require(not any(x['slug']==row['slug'] or x['uid']==row['uid'] for x in records),'tenant MariaDB existente')
    require(verify_inventory(base,records,schemas,accounts)==MARIADB_MEMORY,'inventario MariaDB divergente')
    require(type(pair) is dict and set(pair)=={'active','rollback'} and pair['active']>pair['rollback']>=234,
            'release MariaDB incompatível')
    require(type(services) is dict and services,'servicos protegidos não comprovados')
    return {'version':1,'action':'create-tenant','target':row,'fingerprint':target.fingerprint,
            'release':pair,'baseline':base,'existing':sorted(records,key=lambda x:x['slug']),
            'protected':digest(services)}

def expected(value,step):
    require(type(step) is int and 0<=step<=3,'etapa MariaDB inválida')
    schemas,accounts=expected_sets(value['baseline'],value['existing'])
    row=value['target']
    if step>=1:schemas.add(row['database'])
    if step>=2:accounts.add((row['user'],'localhost'))
    return schemas,accounts

def prove_objects(value,step,runtime):
    schemas,accounts=runtime.objects()
    s,a=expected(value,step)
    require(len(schemas)==len(set(schemas)) and len(accounts)==len(set(accounts))
            and set(schemas)==s and set(accounts)==a,'objetos MariaDB divergentes')
    return True

def create_transaction(runtime,target,value,job,approved,*,confirmed=False,snapshot=False):
    require(confirmed is True and snapshot is True and JOB.fullmatch(job)
            and type(approved) is str and SHA.fullmatch(approved) and digest(value)==approved,
            'confirmacao MariaDB obrigatoria ou plano mudou')
    require(value['target']==tenant_record(target,(value['target']['uid'],value['target']['gid']))
            and target.fingerprint==value['fingerprint'],'identidade MariaDB mudou')
    require(runtime.before(value) is True and prove_objects(value,0,runtime),'host MariaDB mudou')
    row={'version':1,'job':job,'plan':value,'phase':'preparing'}
    runtime.record(row,initial=True)
    def advance(phase):
        nonlocal row
        row={**row,'phase':phase};runtime.record(row,initial=False)
    plan=MariaDBPlan(target.site)
    try:
        for index in range(3):
            budget_guard()
            require(prove_objects(value,index,runtime) and runtime.protected(value) is True,
                    'fronteira MariaDB mudou')
            budget_guard();advance(('database-pending','user-pending','grant-pending')[index])
            require(runtime.ddl(plan,index) is True,'DDL MariaDB não comprovado')
            require(prove_objects(value,index+1,runtime),'DDL MariaDB divergente')
        require(runtime.tenant_proof(plan) is True and runtime.protected(value) is True,'tenant MariaDB não comprovado')
        budget_guard();advance('committing')
        require(runtime.commit(value['target']) is True and runtime.complete(value) is True,
                'registro tenant MariaDB divergente')
        advance('done')
        return value['target']
    except BaseException:
        # Do not DROP even an apparently empty schema: a grant may have made
        # data writable between metadata proof and failure. Preserve all.
        advance('review')
        raise

def ddl(plan,index,*,runner=subprocess.run):
    require(os.geteuid()==0 and type(plan) is MariaDBPlan and type(index) is int and 0<=index<3,
            'DDL MariaDB exige root e plano fixo')
    statement=plan.sql()[index]
    result=runner(['/usr/bin/mariadb','--no-defaults','--protocol=socket','--socket='+MARIADB_SOCKET,
                   '--user=root','--batch','--skip-column-names','--execute',statement],
                  check=True,capture_output=True,text=True,timeout=bounded_timeout(15),env=ENV)
    require(not result.stdout.strip() and not result.stderr.strip(),'DDL MariaDB inconclusivo')
    return True

def inventory():
    budget_guard()
    import bind_site_inventory as inv
    inv.safe_database(inv.DATABASE)
    with closing(inv.connect(inv.DATABASE,True)) as db:
        db.execute('BEGIN')
        require(verify_managed(db)==MARIADB_MEMORY,'host MariaDB não comprovado')
    base=read_record(HOST)['baseline'];directory(TENANTS,private=True)
    records=[read_record(p) for p in sorted(TENANTS.iterdir())]
    schemas,accounts=all_objects()
    require(verify_inventory(base,records,schemas,accounts)==MARIADB_MEMORY,'inventario MariaDB mudou')
    return base,records,schemas,accounts

def root_material(slug,fingerprint,pair):
    require(type(fingerprint) is str and SHA.fullmatch(fingerprint),'site MariaDB inválido')
    target,status,_=load(slug);require(status=='active' and not target.site.local and target.fingerprint==fingerprint,'site ativo mudou')
    acct=read_manifest(manifest_path(slug));verify(target.site,acct);user=pwd.getpwnam(target.site.user)
    require(user.pw_uid==acct['uid'],'UID MariaDB divergente')
    base,records,schemas,accounts=inventory()
    require(not os.path.lexists(TENANTS/(slug+'.json')),'tenant MariaDB existente')
    return target,material(target,(user.pw_uid,user.pw_gid),pair,base,records,schemas,accounts,service_proof())

def review_history(*,create=False):
    directory(ROOT.parent,private=True)
    if not os.path.lexists(HISTORY):
        if not create:return
        HISTORY.mkdir(mode=0o700);sync_directory(ROOT.parent)
    directory(HISTORY,private=True)
    paths=list(HISTORY.iterdir());require(len(paths)<200,'historico MariaDB extenso')
    for path in paths:
        require(path.name.endswith('.json') and JOB.fullmatch(path.stem)
                and read_record(path).get('phase')=='done','tenant anterior exige revisão')

class Runtime:
    def __init__(self,job,target,pair):
        self.job=job;self.target=target;self.pair=pair
    def before(self,value):
        return root_material(self.target.site.slug,self.target.fingerprint,self.pair)[1]==value
    def objects(self):return all_objects()
    def protected(self,value):
        return verified_host() is True and digest(service_proof())==value['protected']
    def record(self,row,*,initial):
        journal(HISTORY/(self.job+'.json'),row,initial=initial)
    def ddl(self,plan,index):return ddl(plan,index)
    def tenant_proof(self,plan):return verify_tenant(plan,[_rows(q) for q in tenant_queries(plan)])
    def commit(self,row):
        path=TENANTS/(row['slug']+'.json');journal(path,row,initial=True)
        return read_record(path)==row
    def complete(self,value):
        base,records,schemas,accounts=inventory()
        return base==value['baseline'] and sorted(records,key=lambda x:x['slug'])==sorted(value['existing']+[value['target']],key=lambda x:x['slug']) and self.protected(value)

def plan(slug,fingerprint,job):
    require(type(job) is str and JOB.fullmatch(job),'pedido MariaDB inválido')
    def action(pair):
        review_history();target,value=root_material(slug,fingerprint,pair)
        return {'site':target.site.slug,'database':value['target']['database'],'user':value['target']['user'],
                'authentication':'unix_socket','approval':digest(value)}
    return locked(job,action)

def apply(slug,fingerprint,job,approved,*,confirm=False,snapshot=False):
    require(confirm is True and snapshot is True and type(job) is str and JOB.fullmatch(job),
            'confirmação MariaDB obrigatória')
    def action(pair):
        review_history();target,value=root_material(slug,fingerprint,pair)
        require(digest(value)==approved,'plano MariaDB mudou')
        review_history(create=True)
        return create_transaction(Runtime(job,target,pair),target,value,job,approved,confirmed=True,snapshot=True)
    return locked(job,action,mutating=True)
