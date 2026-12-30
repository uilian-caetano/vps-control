"""Explicit QA-only Python socket smoke, no public DNS/TLS or real site edits.

Tests real systemd WSGI and ASGI one at a time, using two synthetic UIDs and
private data roots. Caller is a root maintenance adapter holding panel and
account locks. No arbitrary code or paths are accepted from the panel.
"""
import grp,hashlib,http.client,json,os,pwd,re,secrets,socket,stat,subprocess,time
from contextlib import closing
from pathlib import Path
import bind_site_inventory as inventory
import provision_site_account as accounts
from activate_hosting_site import hosting_capacity_budget,read_ips
from hosting_runtime import available_memory,mixed_capacity
from prepare_python_site import packages,secure_environment,_SCRIPT,ENV_ROOT
from site_specs import SiteSpec
from site_python import PythonSite
from site_publication_plan import PublicationTarget
from site_python_runtime import SocketRuntime,UNITS,verify_app,clean_boundary,verify_units,verify_data
from site_python_removal import retire_runtime,exact_file
from site_sftp_qa_smoke import qa_boundary,retire
from site_dependency_maintenance import queue_idle,service_proof
from site_hosting_transaction import require,directory,create,journal,sync_directory
from site_runtime_schema import validate_db
from release_compatibility import APP,compatible_pair
from site_publication_journal import JOB

REPORTS=Path('/var/lib/vps-control-python-smoke')
MINIMUM=199
FLAGS={"wsgi","asgi","uid","own_data","other_data_denied","app_readonly","inet_denied","socket_isolation","runtime_retired","fixtures_retired","panel_unchanged"}
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}


def run(*args,**kwargs):
    return subprocess.run(args,check=True,timeout=kwargs.pop('timeout',30),env=ENV,**kwargs)


def fixture_source(protocol,guard_path):
    require(protocol in ('wsgi','asgi') and re.fullmatch(r'/srv/vps-control/sites/pyqa[0-9a-f]{8}/data/guard.txt',str(guard_path)),
            'fixture Python invalida')
    source=f"""import json,os,pathlib,socket
def evidence():
    data=pathlib.Path(os.environ['VPS_SITE_DATA'])
    own=data/'write-proof.txt'
    own.write_text('qa-python-fixture',encoding='ascii')
    try:
        pathlib.Path({str(guard_path)!r}).read_bytes()
        other_denied=False
    except PermissionError: other_denied=True
    try:
        (pathlib.Path(__file__).parent/'write-forbidden').write_text('fixture')
        app_readonly=False
    except OSError: app_readonly=True
    try:
        peer=socket.socket(socket.AF_INET,socket.SOCK_STREAM);peer.close();inet_denied=False
    except OSError: inet_denied=True
    return json.dumps({{'uid':os.geteuid(),'own_data':own.read_text()=='qa-python-fixture','other_denied':other_denied,'app_readonly':app_readonly,'inet_denied':inet_denied}},separators=(',',':')).encode('ascii')
"""
    if protocol=='wsgi':
        source+="""def app(environ,start_response):
    body=evidence()
    start_response('200 OK',[('Content-Type','application/json'),('Content-Length',str(len(body)))])
    return [body]
"""
    else:
        source+="""async def app(scope,receive,send):
    if scope['type']!='http': return
    body=evidence()
    await send({'type':'http.response.start','status':200,'headers':[(b'content-type',b'application/json'),(b'content-length',str(len(body)).encode())]})
    await send({'type':'http.response.body','body':body})
"""
    return source.encode('ascii')


def verify_evidence(value,uid):
    require(isinstance(value,dict) and set(value)=={'uid','own_data','other_denied','app_readonly','inet_denied'}
            and type(value['uid']) is int and value['uid']==uid and uid>0
            and all(value[k] is True for k in ('own_data','other_denied','app_readonly','inet_denied')),
            'isolamento ou UID Python divergente')
    return True


def read_http(app):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
        peer.settimeout(12);peer.connect(app.socket)
        peer.sendall(('GET / HTTP/1.0\r\nHost: '+app.site.domain+'\r\nConnection: close\r\n\r\n').encode('ascii'))
        response=http.client.HTTPResponse(peer);response.begin()
        require(response.status==200,'fixture Python nao respondeu HTTP 200')
        body=response.read(4097);require(0<len(body)<=4096,'resposta fixture Python invalida')
        return json.loads(body)


def schema_proof():
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        db.execute('BEGIN')
        validate_db(db,6)
        from site_publication_inventory import snapshot
        rows=db.execute('SELECT slug FROM sites ORDER BY slug LIMIT 101').fetchall()
        require(len(rows)<=100,'inventario excede limite')
        result={}
        for (slug,) in rows:
            target,state,_=snapshot(db,slug)
            result[slug]=(target.fingerprint,state)
        return result


def preflight(job,*,confirm=False,snapshot_confirmed=False):
    require(confirm is True and snapshot_confirmed is True and os.geteuid()==0
            and isinstance(job,str) and JOB.fullmatch(job) and Path(__file__).resolve().parent==APP/'installer/debian',
            'homologacao Python exige autorizacao QA e snapshot')
    qa_boundary(True);queue_idle(job);pair=compatible_pair(MINIMUM);packages();schema_proof()
    workers,limits,optional=hosting_capacity_budget(read_ips())
    mixed_capacity(available_memory(),workers,[*limits,192],optional_mib=optional)
    if os.path.lexists(REPORTS):
        directory(REPORTS,private=True);require(len(list(REPORTS.iterdir()))<100,'historico Python exige revisao')
        for prior in REPORTS.iterdir():
            directory(prior,private=True)
            from release_compatibility import root_json
            report=root_json(prior/'report.json')
            require(JOB.fullmatch(prior.name) and report.get('status')=='done','ensaio Python anterior exige revisao')
    return pair


def prepare_fixture(target,guard):
    app=PythonSite(target.site,target.runtime.removeprefix('python-'),'main:app')
    account=accounts.read_manifest(accounts.manifest_path(target.site.slug));accounts.verify(target.site,account)
    secure_environment();root=Path(target.site.root).parent/'app'
    run('/usr/sbin/runuser','-u',target.site.user,'--','/usr/bin/python3','-I','-B','-c',_SCRIPT,
        str(root),target.site.slug,input=fixture_source(app.protocol,Path(guard.site.data_root)/'guard.txt'),
        timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    env=ENV_ROOT/(target.site.slug+'.env')
    create(env,('VPS_SITE_DATA='+target.site.data_root+'\n').encode('ascii'),0o600)
    sync_directory(ENV_ROOT);verify_app(app,account['uid'])
    run('/usr/sbin/runuser','-u',target.site.user,'--','/usr/bin/python3','-I','-B','-c',
        'import pathlib,sys; pathlib.Path(sys.argv[1]).write_text("qa-guard",encoding="ascii")',
        str(Path(target.site.data_root)/'guard.txt'))
    return app,account,env


def prove_socket_isolation(app,other):
    code='import socket,sys; s=socket.socket(socket.AF_UNIX);\ntry:s.connect(sys.argv[1])\nexcept PermissionError:sys.exit(0)\nsys.exit(1)'
    run('/usr/sbin/runuser','-u',other.site.user,'--','/usr/bin/python3','-I','-B','-c',code,app.socket)


def exercise(target,other,app,account,env,folder):
    clean_boundary(target);definitions={k:v for k,v in app.render().items() if k.endswith(('.service','.socket'))}
    paths={}
    for name,body in definitions.items():
        path=UNITS/name;create(path,body.encode('ascii'),0o644)
        paths[path]=(name,exact_file(path,0o644))
    sync_directory(UNITS);paths[env]=('environment',exact_file(env,0o600))
    backend=SocketRuntime()
    try:
        backend.start(app,definitions,UNITS)
        value=read_http(app);verify_evidence(value,account['uid'])
        verify_units(app,definitions)
        proof=Path(target.site.data_root)/'write-proof.txt';info=proof.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==account['uid'] and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==0o600 and info.st_size==17 and proof.read_bytes()==b'qa-python-fixture',
                'escrita privada Python divergente')
        prove_socket_isolation(app,other)
        candidate={'target':target,'app':app,'definitions':definitions,'unit_dir':UNITS,'files':paths}
        require(retire_runtime(candidate,folder,backend=backend)=='disabled','runtime fixture nao retirado')
    except BaseException:
        # Stop only exact still-present fixture units when their identity is
        # independently proved; never delete/restore uncertain files.
        if all((UNITS/name).is_file() and not (UNITS/name).is_symlink() for name in definitions):
            backend.stop(app,definitions,[UNITS/name for name in definitions],UNITS)
        raise
    return True


def verify_under_locks(job,*,confirm=False,snapshot_confirmed=False):
    """Only the root component worker may call this with both locks held."""
    pair=preflight(job,confirm=confirm,snapshot_confirmed=snapshot_confirmed)
    before=service_proof();budget=hosting_capacity_budget(read_ips());real_slugs=schema_proof()
    directory(REPORTS.parent)
    if not os.path.lexists(REPORTS):REPORTS.mkdir(mode=0o700);sync_directory(REPORTS.parent)
    directory(REPORTS,private=True);folder=REPORTS/job;folder.mkdir(mode=0o700);directory(folder,private=True)
    report=folder/'report.json';value={'version':1,'status':'preparing','build':f"{pair['active']:06d}",'flags':{},'fixtures':[]}
    journal(report,value,initial=True)
    try:
        targets=[]
        for n,protocol in enumerate(('wsgi','asgi'),1):
            site=SiteSpec('pyqa'+secrets.token_hex(4),'pyqa'+secrets.token_hex(6)+'.test',local=True)
            require(site.slug not in real_slugs,'fixture coincide com site real')
            with closing(inventory.connect(inventory.DATABASE,True)) as db:
                require(db.execute('SELECT 1 FROM sites WHERE slug=? OR primary_domain=?',(site.slug,site.domain)).fetchone() is None
                        and db.execute('SELECT 1 FROM site_domains WHERE domain=?',(site.domain,)).fetchone() is None,'fixture colide com inventario')
            targets.append(PublicationTarget(n,int(time.time()),site,(site.domain,),'python-'+protocol))
        require(targets[0].site.slug!=targets[1].site.slug,'fixtures repetidas')
        value['fixtures']=[{'slug':t.site.slug,'domain':t.site.domain,'runtime':t.runtime} for t in targets]
        journal(report,value)
        for target in targets:accounts.install(target.site)
        prepared=[prepare_fixture(t,targets[1-i]) for i,t in enumerate(targets)]
        for i,target in enumerate(targets):
            queue_idle(job)
            workers,limits,optional=hosting_capacity_budget(read_ips());mixed_capacity(available_memory(),workers,[*limits,192],optional_mib=optional)
            exercise(target,targets[1-i],*prepared[i],folder/target.site.slug)
            value['flags'][target.runtime.removeprefix('python-')]=True
        for flag in ('uid','own_data','other_data_denied','app_readonly','inet_denied','socket_isolation','runtime_retired'):
            value['flags'][flag]=True
        for target in targets:retire(target)
        value['flags']['fixtures_retired']=True
        require(service_proof()==before and hosting_capacity_budget(read_ips())==budget and schema_proof()==real_slugs,
                'painel ou inventario mudou durante ensaio')
        value['flags']['panel_unchanged']=True;require(set(value['flags'])==FLAGS,'evidencia incompleta')
        journal(report,{**value,'status':'done'})
        return job
    except BaseException:
        journal(report,{**value,'status':'review'})
        raise
