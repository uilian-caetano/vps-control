"""Journaled Redis per-site lifecycle, not exposed to any endpoint yet.

Caller must hold root panel/account locks, verify installed QA pair, capacity,
site identity, package mask, queue exclusivity and explicit admin approval.
Only nonpersistent cache is affected. No site data or packages are removed.
"""
from pathlib import Path
import os,re,stat,subprocess,secrets
from site_optional_database_plan import RedisPlan
from site_optional_database_inventory import STATE,CONFIG,UNITS,RUN,record_for,verify_redis,unit,no_public_database_ports
from site_hosting_transaction import directory,journal,require,create,check_file,sync_directory
from site_hosting_tls_transaction import read_record
from site_dependency_maintenance import service_proof

HISTORY=STATE.parent/'vps-control-redis-history'
JOB=re.compile(r'[a-f0-9]{32}\Z')
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}

def command(*args,check=True):
    return subprocess.run(args,check=check,capture_output=True,text=True,timeout=30,env=ENV)

def safe_parent(path,mode,*,create_if_missing=False):
    directory(path.parent)
    if not os.path.lexists(path):
        require(create_if_missing,'diretorio Redis ausente')
        path.mkdir(mode=mode);path.chmod(mode);sync_directory(path.parent)
    directory(path,private=mode==0o700)
    require(stat.S_IMODE(path.lstat().st_mode)==mode,'diretorio Redis inseguro')

def names(target,config=CONFIG,units=UNITS,run=RUN):
    plan=RedisPlan(target.site)
    return plan,config/(target.site.slug+'.conf'),units/(plan.name+'.service'),run/plan.name

def expected(target,identity,phase):
    require(phase in ('active','preparing','disabling','review'),'fase Redis invalida')
    return {**record_for(target,identity),'status':phase}

def exact_files(plan,config,unit_path,*,optional=False):
    for path,body in ((config,plan.redis_config()),(unit_path,plan.service())):
        if optional and not os.path.lexists(path):continue
        check_file(path,body.encode('ascii'))

def remove_exact(path,content):
    check_file(path,content.encode('ascii'));path.unlink();sync_directory(path.parent)

class Runtime:
    def clean(self,plan,config,unit_path,runtime):
        require(not any(os.path.lexists(p) for p in (config,unit_path,runtime)),'recursos Redis ainda presentes')
        state=unit(plan.name+'.service')
        require(state['LoadState']=='not-found' and state['ActiveState']=='inactive','unidade Redis ainda presente')
        return no_public_database_ports()

    def preflight(self,target,identity,plan):
        # The global service remains masked; this adapter never unmask it.
        from site_optional_database_host_inventory import prove_stock
        prove_stock()
        for package in ('redis-server','redis-tools'):
            require(command('/usr/bin/dpkg-query','-W','-f=${db:Status-Status}',package).stdout.strip()=='installed','prepare os pacotes Redis')
        require(unit('redis-server.service')['LoadState']=='masked','servico global Redis nao bloqueado')
        require(no_public_database_ports(),'listener Redis inesperado')
        return service_proof()

    def verify(self,target,identity,record,config,units,run):
        return verify_redis(target,record,config=config,units=units,run=run,identity=identity)

    def probe(self,plan):
        key='vps-control-check-'+secrets.token_hex(12)
        args=['/usr/sbin/runuser','-u',plan.site.user,'--','/usr/bin/redis-cli','--raw','-s',plan.socket]
        require(command(*args,'PING').stdout.strip()=='PONG','Redis sem resposta')
        require(command(*args,'SET',key,'proof','EX','30').stdout.strip()=='OK','cache Redis indisponivel')
        require(command(*args,'GET',key).stdout.strip()=='proof','cache Redis divergente')
        require(command(*args,'DEL',key).stdout.strip()=='1','cache de prova nao removido')
        result=command(*args,'CONFIG','GET','*',check=False)
        require('NOPERM' in result.stdout+result.stderr,'comando administrativo Redis aceito')
        return True

    def start(self,plan,config,unit_path):
        exact_files(plan,config,unit_path)
        command('/usr/bin/systemd-analyze','verify',str(unit_path))
        command('/usr/bin/systemctl','daemon-reload')
        exact_files(plan,config,unit_path)
        command('/usr/bin/systemctl','enable','--now',plan.name+'.service')
        return self.probe(plan)

    def stop(self,plan,config,unit_path):
        exact_files(plan,config,unit_path,optional=True)
        current=unit(plan.name+'.service')
        if current['LoadState']!='not-found':
            require(os.path.lexists(unit_path) and current['FragmentPath']==str(unit_path) and not current['DropInPaths'],
                    'unidade Redis externa')
            command('/usr/bin/systemctl','disable','--now',plan.name+'.service')
            require(unit(plan.name+'.service')['ActiveState']=='inactive','Redis nao suspenso')
        return True

    def after_remove(self,plan,config,unit_path,runtime):
        command('/usr/bin/systemctl','daemon-reload')
        return self.clean(plan,config,unit_path,runtime)

    def protected(self,before):
        return no_public_database_ports() and service_proof()==before

def boundary(target,identity,job,registry,history,config,units,run):
    require(isinstance(job,str) and JOB.fullmatch(job),'pedido Redis invalido')
    plan,c,u,r=names(target,config,units,run)
    safe_parent(registry,0o700,create_if_missing=True);safe_parent(history,0o700,create_if_missing=True)
    # Config is nonsecret, root owned and only this dedicated directory is traversable.
    safe_parent(config,0o755,create_if_missing=True);directory(units)
    entries=list(history.iterdir());require(len(entries)<200,'historico Redis exige revisao')
    for entry in entries:
        require(re.fullmatch(r'[a-f0-9]{32}\.json',entry.name) and read_record(entry).get('status') in ('done','rolled_back'),'operacao Redis anterior exige revisao')
    marker=registry/(target.site.slug+'.json');log=history/(job+'.json')
    require(not os.path.lexists(log),'pedido Redis repetido')
    return plan,c,u,r,marker,log

def activate(target,identity,job,*,confirm=False,runtime=None,registry=STATE,history=HISTORY,config=CONFIG,units=UNITS,run=RUN):
    require(confirm is True,'confirmacao Redis obrigatoria')
    runtime=runtime or Runtime();registry,history,config,units,run=map(Path,(registry,history,config,units,run))
    plan,c,u,r,marker,log=boundary(target,identity,job,registry,history,config,units,run)
    require(not os.path.lexists(marker) and runtime.clean(plan,c,u,r) is True,'cache Redis anterior exige revisao')
    before=runtime.preflight(target,identity,plan)
    pending=expected(target,identity,'preparing');active=expected(target,identity,'active')
    record={'status':'preparing','action':'activate','site':pending}
    journal(log,record,initial=True);journal(marker,pending,initial=True)
    written=[]
    try:
        for path,body in ((c,plan.redis_config()),(u,plan.service())):
            create(path,body.encode('ascii'),0o644);written.append((path,body));sync_directory(path.parent)
        require(runtime.start(plan,c,u) is True and runtime.verify(target,identity,active,config,units,run)==64
                and runtime.protected(before) is True,'cache Redis nao comprovado')
        journal(marker,active);journal(log,{**record,'status':'done'})
        return {'status':'done','socket':plan.socket}
    except BaseException as error:
        try:
            require(runtime.stop(plan,c,u) is True,'Redis nao parou')
            for path,body in reversed(written):remove_exact(path,body)
            require(runtime.after_remove(plan,c,u,r) is True and runtime.protected(before) is True,'rollback Redis inconclusivo')
            require(read_record(marker) in (pending,active),'registro Redis alterado')
            marker.unlink();sync_directory(registry);journal(log,{**record,'status':'rolled_back'})
        except BaseException as rollback:
            if os.path.lexists(marker):journal(marker,expected(target,identity,'review'))
            journal(log,{**record,'status':'review'})
            raise RuntimeError('cache Redis exige revisao') from rollback
        raise RuntimeError('cache Redis recusado; recursos de prova removidos') from error

def deactivate(target,identity,job,*,confirm=False,runtime=None,registry=STATE,history=HISTORY,config=CONFIG,units=UNITS,run=RUN):
    """Explicitly retire only this volatile cache; no other site data changes."""
    require(confirm is True,'confirmacao Redis obrigatoria')
    runtime=runtime or Runtime();registry,history,config,units,run=map(Path,(registry,history,config,units,run))
    plan,c,u,r,marker,log=boundary(target,identity,job,registry,history,config,units,run)
    active=expected(target,identity,'active')
    require(read_record(marker)==active and runtime.verify(target,identity,active,config,units,run)==64,'cache Redis nao comprovado')
    before=runtime.preflight(target,identity,plan);pending=expected(target,identity,'disabling')
    record={'status':'preparing','action':'deactivate','site':pending}
    journal(log,record,initial=True);journal(marker,pending)
    try:
        require(runtime.stop(plan,c,u) is True,'Redis nao parou')
        remove_exact(u,plan.service());remove_exact(c,plan.redis_config())
        require(runtime.after_remove(plan,c,u,r) is True and runtime.protected(before) is True,'retirada Redis inconclusiva')
        require(read_record(marker)==pending,'registro Redis alterado')
        marker.unlink();sync_directory(registry);journal(log,{**record,'status':'done'})
        return {'status':'done'}
    except BaseException:
        if os.path.lexists(marker):journal(marker,expected(target,identity,'review'))
        journal(log,{**record,'status':'review'})
        raise
