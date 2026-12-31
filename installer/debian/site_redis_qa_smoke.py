"""Explicit, sequential two-UID Redis systemd QA smoke, no real site changes."""
import os,pwd,secrets,subprocess,time,stat
from contextlib import closing
from pathlib import Path
import bind_site_inventory as inventory
import provision_site_account as accounts
from site_specs import SiteSpec
from site_publication_plan import PublicationTarget
from site_optional_database_plan import RedisPlan
from site_optional_database_inventory import STATE,CONFIG,UNITS,RUN,record_for,require_unassigned
from site_redis_lifecycle import Runtime,safe_parent,names,remove_exact
from site_redis_maintenance import capacity
from site_python_qa_smoke import schema_proof
from site_sftp_qa_smoke import qa_boundary,retire
from site_dependency_maintenance import service_proof
from site_python_inline_deploy import queue_guard
from release_compatibility import APP,compatible_pair
from site_publication_journal import JOB
from site_hosting_transaction import require,directory,create,journal,sync_directory
from site_hosting_tls_transaction import read_record
from activate_hosting_site import hosting_capacity_inventory,read_ips

REPORTS=STATE.parent/'redis-smoke'
MINIMUM=214
FLAGS={'uid','cache','administration_denied','cross_uid_denied','runtime_retired','fixtures_retired','panel_unchanged'}
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}

def locked_preflight(job,*,confirm=False,snapshot=False):
    require(confirm is True and snapshot is True and os.geteuid()==0 and isinstance(job,str) and JOB.fullmatch(job)
            and Path(__file__).resolve().parent==APP/'installer/debian','ensaio Redis exige autorizacao e snapshot')
    qa_boundary(True);queue_guard(job);pair=compatible_pair(MINIMUM)
    require(not os.path.lexists(Path('/var/lib/vps-control-component-worker/needs-review')),'manutencao anterior exige revisao')
    budget=hosting_capacity_inventory(read_ips());require(budget[2].total==0,'ensaio Redis exige inventario sem bancos opcionais ativos')
    capacity(*budget)
    if os.path.lexists(REPORTS):
        directory(REPORTS,private=True);entries=list(REPORTS.iterdir());require(len(entries)<100,'historico Redis exige revisao')
        for entry in entries:
            directory(entry,private=True);require(JOB.fullmatch(entry.name) and read_record(entry/'report.json').get('status')=='done','ensaio Redis anterior exige revisao')
    return pair

def prove_denied(plan,other):
    # Use actual kernel socket permission, not redis-cli output or fake credentials.
    code=("import socket,sys\ns=socket.socket(socket.AF_UNIX)\n"
          "try: s.connect(sys.argv[1])\nexcept PermissionError: sys.exit(0)\nsys.exit(1)")
    subprocess.run(['/usr/sbin/runuser','-u',other.site.user,'--','/usr/bin/python3','-I','-B','-c',code,plan.socket],
                   check=True,timeout=10,env=ENV,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def exercise(target,other,*,runtime=None):
    runtime=runtime or Runtime();record=accounts.read_manifest(accounts.manifest_path(target.site.slug));accounts.verify(target.site,record)
    user=pwd.getpwnam(target.site.user);identity=(user.pw_uid,user.pw_gid)
    require(identity[0]==record['uid'] and identity[0]>0 and identity[1]>0,'UID fixture divergente')
    plan,c,u,r=names(target)
    require_unassigned(target.site.slug);safe_parent(CONFIG,0o755,create_if_missing=True);directory(UNITS)
    require(runtime.clean(plan,c,u,r) is True,'fixture Redis ocupada')
    before=runtime.preflight(target,identity,plan)
    written=[]
    try:
        for path,body in ((c,plan.redis_config()),(u,plan.service())):
            create(path,body.encode('ascii'),0o644);written.append((path,body));sync_directory(path.parent)
        require(runtime.start(plan,c,u) is True
                and runtime.verify(target,identity,record_for(target,identity),CONFIG,UNITS,RUN)==64,'fixture Redis nao comprovada')
        prove_denied(plan,other)
        require(runtime.stop(plan,c,u) is True,'fixture Redis nao suspensa')
        for path,body in reversed(written):remove_exact(path,body)
        require(runtime.after_remove(plan,c,u,r) is True and runtime.protected(before) is True,'fixture Redis nao retirada')
        require_unassigned(target.site.slug)
        return True
    except BaseException:
        # Stop only an independently proved exact fixture unit. Do not
        # delete unknown artifacts or replay after interrupted cleanup.
        if os.path.lexists(u):runtime.stop(plan,c,u)
        raise

def verify_under_locks(job,*,confirm=False,snapshot=False):
    pair=locked_preflight(job,confirm=confirm,snapshot=snapshot);before=service_proof();budget=hosting_capacity_inventory(read_ips());real_sites=schema_proof()
    safe_parent(REPORTS,0o700,create_if_missing=True)
    folder=REPORTS/job;folder.mkdir(mode=0o700);directory(folder,private=True);report=folder/'report.json'
    value={'version':1,'status':'preparing','build':f"{pair['active']:06d}",'flags':{},'fixtures':[]}
    journal(report,value,initial=True)
    try:
        targets=[]
        for index in (1,2):
            site=SiteSpec('rdqa'+secrets.token_hex(4),'rdqa'+secrets.token_hex(6)+'.test',local=True)
            require(site.slug not in real_sites and site.slug not in {t.site.slug for t in targets},'fixture coincide com site')
            with closing(inventory.connect(inventory.DATABASE,True)) as db:
                require(db.execute('SELECT 1 FROM sites WHERE slug=? OR primary_domain=?',(site.slug,site.domain)).fetchone() is None
                        and db.execute('SELECT 1 FROM site_domains WHERE domain=?',(site.domain,)).fetchone() is None,'fixture colide com inventario')
            targets.append(PublicationTarget(index,int(time.time()),site,(site.domain,),'php'))
        value['fixtures']=[{'slug':t.site.slug,'domain':t.site.domain} for t in targets];journal(report,value)
        for target in targets:accounts.install(target.site)
        # One 64MiB cache at a time on Lite. The second real UID must
        # fail to connect to the first, and vice versa.
        for i,target in enumerate(targets):
            queue_guard(job);capacity(*hosting_capacity_inventory(read_ips()))
            require(exercise(target,targets[1-i]) is True,'ensaio Redis falhou')
        for flag in ('uid','cache','administration_denied','cross_uid_denied','runtime_retired'):value['flags'][flag]=True
        for target in targets:retire(target)
        value['flags']['fixtures_retired']=True
        require(service_proof()==before and hosting_capacity_inventory(read_ips())==budget and schema_proof()==real_sites,'painel ou inventario alterado')
        value['flags']['panel_unchanged']=True;require(set(value['flags'])==FLAGS,'prova Redis incompleta')
        journal(report,{**value,'status':'done'});return job
    except BaseException as error:
        journal(report,{**value,'status':'review'});raise RuntimeError('ensaio Redis exige revisao') from error
