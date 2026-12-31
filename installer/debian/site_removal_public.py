"""Canonical public runtime removal plan and reversible configuration deactivation.

Does not delete DNS, certificates, account data or the inventory. Caller holds
hosting maintenance and account locks, and must coordinate TLS renewal first.
"""
import ipaddress
import os
from pathlib import Path
import stat

from site_publication_plan import PublicationTarget
from site_hosting_plan import match_http_plan
from site_hosting_tls_plan import plan as tls_plan
from site_hosting_tls_transaction import read_record,check_private_backup,tls_record_for
from site_hosting_transaction import check_file,check_link,create,digest,directory,journal,require,sync_directory


def expected_dns(target,ips):
    """Reconstruct only the operator-approved configuration, not live DNS.
    Deactivation must work even if a domain has already stopped resolving.
    """
    require(isinstance(target,PublicationTarget) and not target.site.local and isinstance(ips,set) and 1<=len(ips)<=4,"site/IP invalido")
    families={4:[],6:[]}
    for value in sorted(ips):
        address=ipaddress.ip_address(value);require(address.is_global and str(address)==value,"IP invalido")
        families[address.version].append(value)
    def record(version):
        return {"status":"resolvido" if families[version] else "sem_registro","addresses":families[version]}
    return {name:{"domain":name,"A":record(4),"AAAA":record(6)} for name in target.names}


def resources(target,ips,occupied,*,base=Path("/"),state=None,disabled_backup=None,recovery_backup=None,maintenance_body=None):
    """Verify exact existing HTTP/TLS and pool journals and actual file bytes."""
    base=Path(base);state=Path(state or base/"var/lib/vps-control-hosting");directory(state,private=True)
    site=target.site;names=list(target.names);answers=expected_dns(target,ips)
    http=read_record(state/(site.slug+".json"))
    candidate,_=match_http_plan(site,names,ips,answers,occupied,http,status="active")
    filename="vps-site-"+site.slug+".conf";config_key="etc/nginx/sites-available/"+filename
    pool_key="etc/php/8.4/fpm/pool.d/"+filename;enabled_key="etc/nginx/sites-enabled/"+filename
    require(http=={"slug":site.slug,"domains":candidate["domains"],"status":"active","enabled":enabled_key,
                   "files":{key:digest(body.encode("ascii")) for key,body in candidate["files"].items()}},"HTTP sem propriedade canonica")
    tls_record=state/("tls-"+site.slug+".json");backup=state/("tls-"+site.slug+"-http.conf")
    tls=None;config=candidate["files"][config_key].encode("ascii")
    if os.path.lexists(tls_record):
        tls=tls_plan(site,names,ips,answers,occupied)
        require(read_record(tls_record)==tls_record_for(tls,"active"),"TLS nao ativo ou divergente; revisar")
        check_private_backup(backup,tls["original"].encode("ascii"))
        config=tls["https"].encode("ascii")
    else:require(not os.path.lexists(backup),"backup TLS sem diario")
    files={base/config_key:config,base/pool_key:candidate["files"][pool_key].encode("ascii")}
    link=base/enabled_key
    require(disabled_backup is None or recovery_backup is None,"limites de recuperação conflitantes")
    if maintenance_body is not None and (disabled_backup is not None or recovery_backup is not None):
        from site_backup_active_maintenance import prove_current
        proof={"slug":site.slug,"files":files,"link":link,"nginx":base/config_key,"tls":tls}
        require(prove_current(proof,maintenance_body,Path(disabled_backup or recovery_backup),paused=disabled_backup is not None),
                "manutenção PHP divergente")
        if disabled_backup is not None:require(not os.path.lexists(site.socket if base==Path("/") else base/site.socket.lstrip("/")),"socket PHP ainda ativo")
    elif recovery_backup is not None:
        # A stopped root worker may have removed only some exact files.
        # Prove every existing file/link, the prior canonical private copy
        # and the original journal before an independent recovery.
        recovery=Path(recovery_backup);directory(recovery,private=True)
        marker=read_record(recovery/"deactivation.json")
        require(marker=={"slug":site.slug,"status":marker.get("status"),
                "files":{str(path):digest(body) for path,body in files.items()},"link":str(link)}
                and marker["status"] in {"preparing","disabled","rolled_back","review"},"diário de recuperação divergente")
        for path,body in files.items():
            check_private_backup(recovery/("nginx.conf" if path==base/config_key else "fpm.conf"),body)
            if os.path.lexists(path):check_file(path,body)
        if os.path.lexists(link):check_link(link,base/config_key)
    elif disabled_backup is None:
        for path,body in files.items():check_file(path,body)
        check_link(link,base/config_key)
    else:
        # Resume only after the prior removal has independently proved that
        # the exact canonical files and link were disabled, not altered.
        backup=Path(disabled_backup);directory(backup,private=True)
        require(all(not os.path.lexists(path) for path in [*files,link]),"configuracao desativada reapareceu")
        require(read_record(backup/"deactivation.json")=={"slug":site.slug,"status":"disabled",
                "files":{str(path):digest(body) for path,body in files.items()},"link":str(link)},"diario de desativacao divergente")
        for path,body in files.items():check_private_backup(backup/("nginx.conf" if path==base/config_key else "fpm.conf"),body)
        require(not os.path.lexists(site.socket if base==Path("/") else base/site.socket.lstrip("/")),"socket PHP ainda ativo")
    return {"slug":site.slug,"files":files,"link":link,"nginx":base/config_key,"tls":tls}


def deactivate(plan,backup,*,syntax,reload_services,require_idle):
    """Disable exactly two verified configuration files plus their one link.

    A private backup is created before unlinking. Rollback restores only the
    successfully removed files, never overwriting an occupied path. Any
    incomplete rollback is preserved as review. No network or DNS writes.
    """
    backup=Path(backup);directory(backup.parent,private=True);backup.mkdir(mode=0o700);directory(backup,private=True)
    files=plan["files"];link=plan["link"];nginx=plan["nginx"]
    require(len(files)==(1 if plan.get("runtime")=="python" else 2) and nginx in files,"plano de desativacao invalido")
    for path,body in files.items():check_file(path,body)
    check_link(link,nginx)
    saved={path:backup/("nginx.conf" if path==nginx else "fpm.conf") for path in files}
    for path,body in files.items():create(saved[path],body,0o600)
    record={"slug":plan["slug"],"status":"preparing","files":{str(path):digest(body) for path,body in files.items()},"link":str(link)}
    state=backup/"deactivation.json";journal(state,record,initial=True)
    removed=[];link_removed=False;reload_attempted=False
    try:
        for path,body in files.items():check_file(path,body)
        check_link(link,nginx);link.unlink();link_removed=True;sync_directory(link.parent)
        for path,body in files.items():
            check_file(path,body);path.unlink();removed.append(path);sync_directory(path.parent)
        syntax();reload_attempted=True;reload_services();require_idle()
        require(all(not os.path.lexists(path) for path in [*files,link]),"configuracao reapareceu")
        journal(state,{**record,"status":"disabled"});return "disabled"
    except BaseException as error:
        try:
            for path in removed:
                require(not os.path.lexists(path),"destino ocupado durante rollback")
                check_private_backup(saved[path],files[path]);create(path,files[path],0o644);sync_directory(path.parent)
            if link_removed:
                require(not os.path.lexists(link),"link ocupado durante rollback")
                os.symlink(str(nginx),link);sync_directory(link.parent)
            for path,body in files.items():check_file(path,body)
            check_link(link,nginx);syntax()
            if reload_attempted:reload_services()
            journal(state,{**record,"status":"rolled_back"})
        except BaseException as rollback_error:
            journal(state,{**record,"status":"review"});raise RuntimeError("desativacao e rollback inconclusivos") from rollback_error
        raise RuntimeError("desativacao recusada; configuracao restaurada") from error
