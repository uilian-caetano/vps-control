"""Verified Python retirement boundaries; no permanent site-file deletion.

Caller holds maintenance/account locks, revokes SFTP first and separately
holds Certbot locks for a public TLS site. Root files are copied to a
private unique removal history before unlinking; failures require review.
"""
import os,stat
from pathlib import Path
from site_python_runtime import (STATE,PREPARATION,LEGACY_STATE,UNITS,app_for,
                                 app_paths,check_record,preparation_record,
                                 verify_app,verify_units,clean_boundary,SocketRuntime)
from site_python_publication import plan
from site_python_http_transaction import record_for
from site_removal_public import expected_dns,deactivate
from site_hosting_transaction import require,directory,check_file,check_link,create,digest,journal,sync_directory
from site_hosting_tls_transaction import read_record,tls_record_for,check_private_backup


def exact_file(path,mode,limit=16384):
    """Capture exact identity and bytes, without following links."""
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==mode and 0<info.st_size<=limit,"arquivo Python inseguro")
        body=os.read(fd,limit+1)
        require(len(body)==info.st_size,"arquivo Python alterado")
        return (body,mode,info.st_dev,info.st_ino)
    finally:os.close(fd)


def private_copy(path,snapshot,backup):
    require(exact_file(path,snapshot[1])==snapshot,"arquivo Python mudou")
    create(backup,snapshot[0],0o600);sync_directory(backup.parent)
    check_private_backup(backup,snapshot[0])


def unlink_exact(path,snapshot,backup):
    require(exact_file(path,snapshot[1])==snapshot,"arquivo Python mudou antes de retirar")
    check_private_backup(backup,snapshot[0])
    path.unlink();sync_directory(path.parent)
    require(not os.path.lexists(path),"arquivo Python reapareceu")


def runtime_plan(target,state,account,*,registry=STATE,preparation=PREPARATION,unit_dir=UNITS,legacy=LEGACY_STATE):
    """Refuse unknown partial resources; capture only exact managed ones."""
    app=app_for(target)
    registry,preparation,unit_dir,legacy=map(Path,(registry,preparation,unit_dir,legacy))
    for folder in (registry,preparation,legacy):
        if os.path.lexists(folder):directory(folder,private=True)
    require(not os.path.lexists(legacy/(app.site.slug+".json")),"runtime Python legado exige revisao")
    marker=registry/(app.site.slug+".json");prep=preparation/(app.site.slug+".json")
    root,_,_,_,env=app_paths(app)
    files={}
    if os.path.lexists(prep):
        require(state in {"reserved","active"} and account is not None and
                read_record(prep)==preparation_record(target,"prepared"),"preparo Python parcial")
        verify_app(app,account["uid"])
        files[prep]=("preparation.json",exact_file(prep,0o600))
        files[env]=("environment",exact_file(env,0o600))
    else:
        require(not os.path.lexists(root) and not os.path.lexists(env),"aplicacao Python sem diario")
    definitions={}
    if os.path.lexists(marker):
        require(prep in files,"registro Python sem preparo")
        value=read_record(marker)
        if value.get("phase")=="active":
            require(state in {"reserved","active"},"runtime fora do inventario")
            check_record(target,value);definitions=value["units"]
            verify_units(app,definitions,unit_dir=unit_dir)
            for name,body in definitions.items():
                path=unit_dir/name;check_file(path,body.encode("ascii"))
                files[path]=(name,exact_file(path,0o644))
        elif value.get("phase")=="rolled_back":
            require(state=="reserved","rollback Python fora do inventario")
            check_record(target,value,"rolled_back");clean_boundary(target,unit_dir=unit_dir)
        else:raise RuntimeError("runtime Python anterior exige revisao")
        files[marker]=("runtime.json",exact_file(marker,0o600))
    else:
        require(state!="active","site Python ativo sem runtime")
        clean_boundary(target,unit_dir=unit_dir)
    return {"target":target,"app":app,"definitions":definitions,"files":files,"unit_dir":unit_dir}


def retire_runtime(candidate,backup,*,backend=None):
    """Stop exact units, preserve private copies, then remove exact files.

    A failure stays review; never restart unknown or partially removed units.
    Application/data remain in the original tree until caller quarantines it.
    """
    backend=backend or SocketRuntime();backup=Path(backup);directory(backup.parent,private=True)
    backup.mkdir(mode=0o700);directory(backup,private=True)
    files=candidate["files"];definitions=candidate["definitions"];app=candidate["app"]
    target=candidate["target"];unit_dir=candidate["unit_dir"]
    marker=backup/"retirement.json"
    require(len({name for name,_ in files.values()})==len(files),"backup Python duplicado")
    record={"fingerprint":target.fingerprint,"status":"preparing",
            "files":{name:digest(snapshot[0]) for name,snapshot in files.values()}}
    journal(marker,record,initial=True)
    try:
        for path,(name,snapshot) in files.items():private_copy(path,snapshot,backup/name)
        if definitions:
            written=[unit_dir/name for name in definitions]
            require(backend.stop(app,definitions,written,unit_dir) is True,"runtime Python nao parou")
        # Remove exact systemd files, reload/prove clean before retiring
        # metadata. A partial error is preserved for manual review.
        for path in sorted(files,key=str):
            if path.parent==unit_dir:
                name,snapshot=files[path];unlink_exact(path,snapshot,backup/name)
        if definitions:require(backend.after_remove(target,unit_dir) is True,"fronteira Python nao vazia")
        else:clean_boundary(target,unit_dir=unit_dir)
        for path in sorted(files,key=str):
            if path.parent!=unit_dir:
                name,snapshot=files[path];unlink_exact(path,snapshot,backup/name)
        journal(marker,{**record,"status":"disabled"})
        return "disabled"
    except BaseException:
        journal(marker,{**record,"status":"review"});raise


def public_resources(target,ips,occupied,*,base=Path("/"),state=None,active=True):
    """Canonical Python host only; no PHP pool and no adoption of unknown TLS."""
    base=Path(base);state=Path(state or base/"var/lib/vps-control-hosting");directory(state,private=True)
    app=app_for(target);slug=target.site.slug
    candidate=plan(app,list(target.names),ips,expected_dns(target,ips),occupied)
    expected=record_for(target,candidate,"active" if active else "rolled_back")
    path=base/candidate["nginx_file"];link=base/expected["enabled"]
    marker=state/(slug+".json");tls_marker=state/("tls-"+slug+".json");tls_backup=state/("tls-"+slug+"-http.conf")
    pool=base/"etc/php/8.4/fpm/pool.d"/path.name
    php_socket=base/target.site.socket.lstrip("/")
    require(not os.path.lexists(pool) and not os.path.lexists(php_socket),"pool PHP inesperado")
    if not active:
        require(not any(os.path.lexists(p) for p in (path,link,tls_marker,tls_backup)),"HTTP/TLS Python requer revisao")
        if os.path.lexists(marker):require(read_record(marker)==expected,"rollback HTTP Python divergente")
        return None
    require(read_record(marker)==expected,"diario HTTP Python divergente")
    config=candidate["original"].encode("ascii");tls=None
    if os.path.lexists(tls_marker):
        require(read_record(tls_marker)==tls_record_for(candidate,"active"),"TLS Python nao ativo ou divergente")
        check_private_backup(tls_backup,candidate["original"].encode("ascii"))
        config=candidate["https"].encode("ascii");tls=candidate
    else:require(not os.path.lexists(tls_backup),"backup TLS sem diario")
    check_file(path,config);check_link(link,path)
    return {"slug":slug,"runtime":"python","files":{path:config},"link":link,"nginx":path,"tls":tls}
