"""Verified Python runtime inventory and isolated socket lifecycle primitives.

No panel entry point yet. Existing manual Python manifests are not adopted.
The caller will hold the hosting maintenance and account locks and prove
inventory identity and mixed capacity before mutating any resources.
"""
import os,stat,grp,json,subprocess
from pathlib import Path
from site_python import PythonSite
from site_publication_plan import PublicationTarget
from site_hosting_transaction import require,directory,check_file,create,journal,sync_directory
from site_hosting_tls_transaction import read_record

STATE=Path('/var/lib/vps-control-hosting/python-runtime')
LEGACY_STATE=Path('/var/lib/vps-control-python')
PREPARATION=Path('/var/lib/vps-control-hosting/python-preparation')
UNITS=Path('/etc/systemd/system')
ENV_ROOT=Path('/etc/vps-control-sites/python')
FIELDS={'version','phase','fingerprint','runtime','entry','memory_mib','cpu_percent','units'}


def app_for(target):
    """Only a persisted, explicitly chosen Python runtime may select code."""
    require(isinstance(target,PublicationTarget) and target.runtime in {'python-wsgi','python-asgi'},'runtime Python nao selecionado')
    return PythonSite(target.site,target.runtime.removeprefix('python-'),'main:app')


def preparation_record(target,status):
    require(status in {'preparing','prepared','review'},'estado de preparo invalido')
    app_for(target)
    return {'version':1,'slug':target.site.slug,'fingerprint':target.fingerprint,'runtime':target.runtime,'status':status}


def record_for(target,phase):
    require(phase in {'preparing','active','rolled_back','review'},'fase Python invalida')
    app=app_for(target)
    units={name:body for name,body in app.render().items() if name.endswith(('.socket','.service'))}
    return {'version':1,'phase':phase,'fingerprint':target.fingerprint,'runtime':target.runtime,
            'entry':app.entry,'memory_mib':app.memory,'cpu_percent':app.cpu,'units':units}


def check_record(target,value,phase='active'):
    require(isinstance(value,dict) and set(value)==FIELDS and type(value['version']) is int
            and type(value['memory_mib']) is int and type(value['cpu_percent']) is int
            and value==record_for(target,phase),'manifesto runtime Python divergente')
    return app_for(target)


def app_paths(app):
    root=Path('/srv/vps-control/sites')/app.site.slug/'app'
    return root,root/'.venv',root/'.venv/bin',root/'.venv/bin/python3',ENV_ROOT/(app.site.slug+'.env')


def verify_data(path,uid):
    """The mandatory systemd ReadWritePaths directory must already exist.

    Preserve an existing private SQLite data directory; never follow a link
    or chmod/chown tenant data as root to force a match.
    """
    path=Path(path);info=path.lstat()
    require(path.resolve()==path and stat.S_ISDIR(info.st_mode) and info.st_uid==uid
            and stat.S_IMODE(info.st_mode)==0o700,'diretorio privado de dados Python divergente')
    return True


def verify_app(app,uid):
    """Verify app boundary, never execute site files with root privileges."""
    root,venv,binary_dir,interpreter,environment=app_paths(app)
    for path in (root,venv,binary_dir):
        info=path.lstat()
        require(path.resolve()==path and stat.S_ISDIR(info.st_mode) and info.st_uid==uid and not info.st_mode&0o022,
                'diretorio de app Python divergente')
    verify_data(root.parent/'data',uid)
    info=interpreter.lstat()
    require(interpreter.resolve()==interpreter and stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_nlink==1
            and not info.st_mode&0o022 and bool(info.st_mode&0o100),'interpretador do site divergente')
    directory(ENV_ROOT,private=True)
    info=environment.lstat();expected=('VPS_SITE_DATA='+app.site.data_root+'\n').encode('ascii')
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600
            and info.st_size==len(expected) and environment.read_bytes()==expected,'ambiente Python divergente')
    return True


def ctl(*args,check=True):
    return subprocess.run(['/usr/bin/systemctl',*args],check=check,timeout=25,capture_output=True,text=True)


def state(name):
    value=ctl('is-active',name,check=False).stdout.strip()
    require(value in {'active','inactive','unknown','failed','activating','deactivating'},'estado systemd Python inconclusivo')
    return value


def verify_units(app,definitions,*,unit_dir=UNITS):
    require(set(definitions)=={app.name+'.service',app.name+'.socket'},'conjunto Python divergente')
    directory(unit_dir)
    for name,body in definitions.items():
        check_file(unit_dir/name,body.encode('ascii'))
        require(ctl('show','-p','FragmentPath','--value',name).stdout.strip()==str(unit_dir/name)
                and not ctl('show','-p','DropInPaths','--value',name).stdout.strip(),'unidade Python nao gerenciada')
    require(state(app.name+'.socket')=='active'
            and ctl('is-enabled',app.name+'.socket').stdout.strip()=='enabled','socket Python nao persistente')
    require(state(app.name+'.service') in {'active','inactive'},'servico Python inconclusivo')
    info=Path(app.socket).lstat()
    require(stat.S_ISSOCK(info.st_mode) and info.st_uid==0 and info.st_gid==grp.getgrnam('www-data').gr_gid
            and stat.S_IMODE(info.st_mode)==0o660,'socket Python inseguro')
    return True


def verify_live(target,value,*,unit_dir=UNITS):
    app=check_record(target,value)
    from provision_site_account import manifest_path,read_manifest,verify
    account=read_manifest(manifest_path(app.site.slug));verify(app.site,account)
    verify_app(app,account['uid']);verify_units(app,value['units'],unit_dir=unit_dir)
    return app.memory


def clean_boundary(target,*,unit_dir=UNITS):
    """No unknown managed units, sockets or partial runtime can be adopted."""
    app=app_for(target)
    require(all(not os.path.lexists(unit_dir/(app.name+suffix)) for suffix in ('.service','.socket'))
            and not os.path.lexists(app.socket),'runtime Python preexistente')
    for suffix in ('.service','.socket'):
        require(ctl('show','-p','LoadState','--value',app.name+suffix,check=False).stdout.strip()=='not-found','unidade Python externa')
    return True


def configured_budget(db,*,registry=STATE,unit_dir=UNITS,legacy=LEGACY_STATE,proof=verify_live,empty=clean_boundary):
    """Budget every verified active socket, including reserved sites.

    Missing active app, partial or legacy manifest, orphan unit and unknown
    runtime state refuse admission instead of undercounting configured RAM.
    """
    from site_publication_inventory import snapshot
    directory(unit_dir)
    if os.path.lexists(legacy):
        directory(legacy,private=True);require(not any(Path(legacy).iterdir()),"runtime Python legado exige revisao")
    rows=[]
    version=db.execute('PRAGMA user_version').fetchone()[0]
    if version==6:
        rows=db.execute("SELECT slug FROM sites WHERE runtime IN ('python-wsgi','python-asgi') ORDER BY slug LIMIT 101").fetchall()
    require(len(rows)<=100,'limite de apps Python')
    targets={slug:snapshot(db,slug)[:2] for (slug,) in rows}
    registry=Path(registry);files=set()
    if os.path.lexists(registry):
        directory(registry,private=True)
        files={p.name for p in registry.iterdir()}
    require(files<={slug+'.json' for slug in targets},'registro Python orfao ou legado')
    expected_units=set();limits=[]
    for slug,(target,site_state) in targets.items():
        path=registry/(slug+'.json')
        if path.name in files:
            value=read_record(path)
            phase=value.get('phase')
            if phase=='rolled_back':
                require(site_state=='reserved','rollback Python em site ativo')
                check_record(target,value,'rolled_back');empty(target,unit_dir=unit_dir)
                continue
            require(site_state in {'reserved','active'} and phase=='active','runtime Python parcial exige revisao')
            limit=proof(target,value,unit_dir=unit_dir)
            require(type(limit) is int and limit==app_for(target).memory,'limite Python nao comprovado')
            expected_units.update(record_for(target,'active')['units']);limits.append(limit)
        else:
            require(site_state!='active','site Python ativo sem runtime')
            empty(target,unit_dir=unit_dir)
    actual={p.name for p in unit_dir.iterdir() if p.name.startswith('vps-python-') and p.name.endswith(('.service','.socket'))}
    require(actual==expected_units,'unidade Python externa ou ausente')
    return limits


class SocketRuntime:
    """Fixed systemd adapter. Caller holds maintenance/account locks."""

    def preflight(self,target,unit_dir):
        require(os.geteuid()==0 and Path('/proc/1/comm').read_text().strip()=='systemd','root/systemd obrigatorio')
        from provision_site_account import read_manifest,manifest_path,verify
        from site_publication_inventory import load
        from activate_hosting_site import read_ips,hosting_capacity_budget
        from hosting_runtime import mixed_capacity,available_memory
        current,state,_=load(target.site.slug);require(current==target and state=='reserved','inventario Python divergente')
        app=app_for(target);account=read_manifest(manifest_path(app.site.slug));verify(app.site,account)
        directory(PREPARATION,private=True)
        require(read_record(PREPARATION/(app.site.slug+".json"))==preparation_record(target,"prepared"),"preparo Python nao comprovado")
        verify_app(app,account['uid']);clean_boundary(target,unit_dir=unit_dir)
        workers,limits,optional=hosting_capacity_budget(read_ips())
        mixed_capacity(available_memory(),workers,[*limits,app.memory],optional_mib=optional)

    def start(self,app,definitions,unit_dir):
        from deploy_python import probe
        names=sorted(definitions);paths=[str(unit_dir/name) for name in names]
        subprocess.run(['/usr/bin/systemd-analyze','verify',*paths],check=True,timeout=30,capture_output=True)
        ctl('daemon-reload')
        for name,body in definitions.items():check_file(unit_dir/name,body.encode('ascii'))
        ctl('enable','--now',app.name+'.socket')
        probe(app)
        # Starter is not published yet. Keep only its socket listening.
        ctl('stop',app.name+'.service')
        require(state(app.name+'.service')=='inactive','app inicial nao suspensa')
        return verify_units(app,definitions,unit_dir=unit_dir)

    def verify(self,app,definitions,unit_dir):
        return verify_units(app,definitions,unit_dir=unit_dir)

    def stop(self,app,definitions,written,unit_dir):
        """Stop only exact units created by this transaction."""
        for path in written:check_file(path,definitions[path.name].encode('ascii'))
        for name in (app.name+'.socket',app.name+'.service'):
            fragment=ctl('show','-p','FragmentPath','--value',name,check=False).stdout.strip()
            load=ctl('show','-p','LoadState','--value',name,check=False).stdout.strip()
            if load=='not-found':
                require(not fragment,'unidade externa Python')
                continue
            require(fragment==str(unit_dir/name) and unit_dir/name in written
                    and not ctl('show','-p','DropInPaths','--value',name).stdout.strip(),'unidade Python nao gerenciada')
            if name.endswith('.socket'):ctl('disable','--now',name)
            else:ctl('stop',name)
        require(not os.path.lexists(app.socket),'socket Python ainda presente')
        return True

    def after_remove(self,target,unit_dir):
        ctl('daemon-reload')
        return clean_boundary(target,unit_dir=unit_dir)


def install_prepared_socket(target,*,runtime=None,registry=STATE,unit_dir=UNITS,retry=False):
    """Transaction for a prepared application and its exact socket units.

    The caller must supply an already verified target under both locks. Only
    a complete rollback permits explicit retry. No application/data files
    are removed, and no public listener or Nginx configuration is changed.
    """
    require(type(retry) is bool,'retry invalido')
    runtime=runtime or SocketRuntime();registry,unit_dir=map(Path,(registry,unit_dir))
    app=app_for(target);value=record_for(target,'preparing');definitions=value['units']
    directory(registry.parent);directory(unit_dir)
    if not os.path.lexists(registry):registry.mkdir(mode=0o700);registry.chmod(0o700);sync_directory(registry.parent)
    directory(registry,private=True)
    marker=registry/(app.site.slug+'.json')
    if retry:check_record(target,read_record(marker),'rolled_back')
    else:require(not os.path.lexists(marker),'runtime Python anterior exige revisao')
    runtime.preflight(target,unit_dir)
    journal(marker,value,initial=not retry)
    written=[]
    try:
        for name,body in sorted(definitions.items()):
            path=unit_dir/name
            require(not os.path.lexists(path),'unidade Python ocupada')
            create(path,body.encode('ascii'),0o644);written.append(path)
        sync_directory(unit_dir)
        require(runtime.start(app,definitions,unit_dir) is True and runtime.verify(app,definitions,unit_dir) is True,'runtime Python sem prova')
        journal(marker,record_for(target,'active'))
        return app
    except BaseException as error:
        try:
            require(runtime.stop(app,definitions,written,unit_dir) is True,'runtime Python nao parou')
            for path in written:check_file(path,definitions[path.name].encode('ascii'));path.unlink()
            sync_directory(unit_dir)
            require(runtime.after_remove(target,unit_dir) is True,'rollback Python inconclusivo')
            journal(marker,record_for(target,'rolled_back'))
        except BaseException as rollback:
            journal(marker,record_for(target,'review'))
            raise RuntimeError('runtime Python requer revisao') from rollback
        raise RuntimeError('runtime Python recusado; unidades restauradas') from error


def activate_selected_runtime(slug,fingerprint,*,confirm=False,retry=False):
    """Prepare and enable a persisted Python choice, no DNS or Nginx writes."""
    import fcntl,re
    from activate_hosting_site import LOCK
    from provision_site_account import state_lock
    from prepare_python_site import prepare
    from site_publication_inventory import load
    require(confirm is True and type(retry) is bool and os.geteuid()==0
            and isinstance(fingerprint,str) and re.fullmatch(r'[a-f0-9]{64}',fingerprint),'confirmacao Python invalida')
    from site_python_ready import check as python_ready
    require(python_ready(),"Python ainda nao homologado na VPS")
    target,site_state,_=load(slug);require(target.fingerprint==fingerprint and site_state=='reserved','inventario Python divergente')
    app=app_for(target)
    # The preparer obtains both locks and writes a root-owned checkpoint. It
    # returns an already prepared application only after independent proof.
    require(prepare(slug,app.protocol,expected_fingerprint=fingerprint)==app,'preparo Python divergente')
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,'trava insegura')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account_fd=state_lock()
        try:
            require(python_ready(),"homologacao Python divergente")
            current,state_now,_=load(slug);require(current==target and state_now=='reserved','inventario mudou depois de preparar')
            path=STATE/(slug+'.json')
            if os.path.lexists(path):
                directory(STATE,private=True)
                value=read_record(path)
                if value.get('phase')=='active':
                    require(not retry and verify_live(target,value)==app.memory,'runtime ativo requer revisao')
                    return app
            return install_prepared_socket(target,retry=retry)
        finally:os.close(account_fd)
    finally:os.close(fd)


if __name__=='__main__':
    import argparse,sqlite3
    parser=argparse.ArgumentParser();parser.add_argument('slug');parser.add_argument('fingerprint')
    parser.add_argument('--confirm',action='store_true');parser.add_argument('--retry',action='store_true')
    args=parser.parse_args()
    try:
        value=activate_selected_runtime(args.slug,args.fingerprint,confirm=args.confirm,retry=args.retry)
        print('OK socket Python isolado de',value.site.slug,'; nenhum HTTP/DNS publicado')
    except (OSError,RuntimeError,ValueError,sqlite3.Error,subprocess.SubprocessError):
        raise SystemExit('FALHA: runtime Python recusado; revise estado protegido')
