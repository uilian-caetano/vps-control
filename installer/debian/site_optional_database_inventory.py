"""Read-only, independently verified reservations for optional databases.

No activation or configuration changes. Unknown external/partial services,
orphan units and records, or mismatched resource limits refuse admission.
"""
from pathlib import Path
import hashlib,os,re,stat,subprocess,pwd
from site_optional_database_plan import RedisPlan,REDIS_MEMORY,MAX_SITES
from site_hosting_transaction import directory,check_file,require
from site_hosting_tls_transaction import read_record
from site_publication_inventory import snapshot
from provision_site_account import manifest_path,read_manifest,verify

STATE=Path('/var/lib/vps-control-hosting/optional-databases')
CONFIG=Path('/etc/vps-control-redis')
UNITS=Path('/etc/systemd/system')
RUN=Path('/run')
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}
NAME=re.compile(r'vps-redis-[a-z][a-z0-9-]{1,18}[a-z0-9]\.service\Z')
SLUG=re.compile(r'[a-z][a-z0-9-]{1,18}[a-z0-9]\Z')
STOCK=('redis-server.service','redis.service','mariadb.service','mysql.service','mariadb.socket','mysql.socket','mysqld.service','mysqld.socket')

def digest(body):return hashlib.sha256(body.encode('ascii')).hexdigest()

def record_for(target,identity):
    plan=RedisPlan(target.site)
    require(isinstance(identity,tuple) and len(identity)==2 and all(type(x) is int and x>0 for x in identity),'UID Redis invalido')
    return {'slug':target.site.slug,'site_id':target.id,'created_at':target.created_at,'domain':target.site.domain,
            'uid':identity[0],'gid':identity[1],'kind':'redis','status':'active',
            'config_sha256':digest(plan.redis_config()),'unit_sha256':digest(plan.service()),'memory_mib':REDIS_MEMORY}

def unit(name):
    require(name in STOCK or name=='vps-control-mariadb.service' or NAME.fullmatch(name),'unidade de banco invalida')
    options=('LoadState','ActiveState','UnitFileState','FragmentPath','DropInPaths','MemoryMax')
    result=subprocess.run(['/usr/bin/systemctl','show',*[f'--property={x}' for x in options],name],
                          capture_output=True,text=True,timeout=10,env=ENV)
    pairs=[line.split('=',1) for line in result.stdout.splitlines() if '=' in line]
    value=dict(pairs)
    require(len(pairs)==len(value) and set(value)<=set(options),'estado de banco inconclusivo')
    if value.get('LoadState')=='not-found' and value.get('ActiveState')=='inactive':return value
    require(set(value)==set(options) and result.returncode==0,'estado de banco inconclusivo')
    return value

def loaded_redis_units():
    result=subprocess.run(['/usr/bin/systemctl','list-units','--all','--plain','--no-legend','--no-pager','vps-redis-*.service'],
                          check=True,capture_output=True,text=True,timeout=10,env=ENV)
    names=set()
    for line in result.stdout.splitlines():
        fields=line.split()
        require(bool(fields) and NAME.fullmatch(fields[0]) and fields[0] not in names,'unidade Redis inesperada')
        names.add(fields[0])
    return names

def stock_absent(reader=unit):
    # Package presence alone is not activation. Only absent or explicitly
    # masked inactive stock services can be excluded from reservation.
    for name in STOCK:
        row=reader(name)
        load,active=row['LoadState'],row['ActiveState']
        require(active=='inactive' and load in ('not-found','masked'),'banco global existente exige revisao')
    return True

def verify_redis(target,record,*,config=CONFIG,units=UNITS,run=RUN,reader=unit,identity=None):
    if identity is None:
        account=read_manifest(manifest_path(target.site.slug));verify(target.site,account)
        user=pwd.getpwnam(target.site.user);identity=(user.pw_uid,user.pw_gid)
    require(record==record_for(target,identity),'registro Redis divergente')
    plan=RedisPlan(target.site)
    directory(units);directory(config)
    check_file(config/(target.site.slug+'.conf'),plan.redis_config().encode('ascii'))
    name=plan.name+'.service';file=units/name
    check_file(file,plan.service().encode('ascii'))
    state=reader(name)
    require(state['LoadState']=='loaded' and state['ActiveState']=='active'
            and state['UnitFileState']=='enabled' and state['FragmentPath']==str(file)
            and not state['DropInPaths'] and state['MemoryMax']==str(REDIS_MEMORY*1024*1024),
            'servico Redis nao comprovado')
    uid,gid=identity
    require(type(uid) is int and type(gid) is int and uid>0 and gid>0,'UID Redis invalido')
    folder=run/plan.name;info=folder.lstat()
    require(stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==identity and stat.S_IMODE(info.st_mode)==0o700,'runtime Redis inseguro')
    sock=(folder/'redis.sock').lstat()
    require(stat.S_ISSOCK(sock.st_mode) and (sock.st_uid,sock.st_gid)==identity and stat.S_IMODE(sock.st_mode)==0o700,
            'socket Redis inseguro')
    return REDIS_MEMORY

def no_public_database_ports(paths=(Path('/proc/net/tcp'),Path('/proc/net/tcp6'))):
    for path in paths:
        for line in path.read_text().splitlines()[1:]:
            fields=line.split()
            require(len(fields)>=4 and re.fullmatch(r'[A-Fa-f0-9]+:[A-Fa-f0-9]{4}',fields[1]),'inventario TCP inconclusivo')
            port=int(fields[1].split(':')[1],16)
            require(fields[3]!='0A' or port not in (3306,6379),'listener de banco exige revisao')
    return True

def configured_reservations(db,*,registry=STATE,config=CONFIG,units=UNITS,run=RUN,reader=unit,loaded=loaded_redis_units,proof=verify_redis,port_check=no_public_database_ports):
    """Legacy Redis-only proof, requiring all stock services inactive."""
    stock_absent(reader);require(port_check() is True,"portas de banco nao comprovadas")
    return redis_ledger(db,registry=registry,config=config,units=units,run=run,reader=reader,loaded=loaded,proof=proof)


def redis_ledger(db,*,registry=STATE,config=CONFIG,units=UNITS,run=RUN,reader=unit,loaded=loaded_redis_units,proof=verify_redis):
    """Private Redis records only; caller must independently prove stock and ports."""
    registry,config,units,run=map(Path,(registry,config,units,run))
    directory(units)
    files=set()
    if os.path.lexists(registry):
        directory(registry,private=True)
        files={p.name for p in registry.iterdir()}
        require(len(files)<=MAX_SITES and all(x.endswith('.json') and SLUG.fullmatch(x[:-5]) for x in files),'inventario Redis divergente')
    slugs=sorted(x[:-5] for x in files)
    expected_conf={s+'.conf' for s in slugs};expected_units={'vps-redis-'+s+'.service' for s in slugs}
    if os.path.lexists(config):
        directory(config);require({p.name for p in config.iterdir()}==expected_conf,'configuracao Redis orfa')
    else:require(not expected_conf,'configuracao Redis ausente')
    require({p.name for p in units.glob('vps-redis-*.service')}==expected_units and loaded()==expected_units,
            'unidade Redis orfa ou ausente')
    require({p.name for p in run.glob('vps-redis-*')}=={'vps-redis-'+s for s in slugs},'runtime Redis orfao')
    total=0
    for slug in slugs:
        target,status,_=snapshot(db,slug)
        require(status=='active' and target.site.slug==slug,'site Redis nao ativo')
        total+=proof(target,read_record(registry/(slug+'.json')),config=config,units=units,run=run,reader=reader)
    require(total==len(slugs)*REDIS_MEMORY,'reserva Redis divergente')
    return total

def require_unassigned(slug,*,registry=STATE,config=CONFIG,units=UNITS,run=RUN,reader=unit):
    """Domain removal guard; no destructive cache cleanup implicitly."""
    require(isinstance(slug,str) and SLUG.fullmatch(slug),'site invalido')
    name='vps-redis-'+slug
    require(not any(os.path.lexists(path) for path in (registry/(slug+'.json'),config/(slug+'.conf'),units/(name+'.service'),run/name)),
            'desative o cache Redis antes de remover o site')
    status=reader(name+'.service')
    require(status['LoadState']=='not-found' and status['ActiveState']=='inactive','runtime Redis exige revisao')
    return True


def managed_reservations(db,*,registry=STATE,config=CONFIG,units=UNITS,run=RUN,proof=configured_reservations):
    """Legacy QA with no managed optional resource keeps its current budget.

    Once any managed boundary is present, prove the complete independent
    ledger, stock absence and listeners. Unrecognized managed artifacts must
    never count as zero. External engines are not activated by this adapter.
    """
    registry,config,units,run=map(Path,(registry,config,units,run))
    if (not os.path.lexists(registry) and not os.path.lexists(config)
            and not any(units.glob('vps-redis-*.service')) and not any(run.glob('vps-redis-*'))):
        return 0
    return proof(db,registry=registry,config=config,units=units,run=run)
