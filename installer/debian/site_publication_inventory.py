"""Read-only trusted inventory snapshot for the automatic hosting worker."""
from contextlib import closing
import os
from pathlib import Path
import stat
import time

from site_publication_plan import PublicationTarget,next_stage
from site_specs import SiteSpec
from site_hosting_transaction import check_file,check_link,digest,require
from site_hosting_tls_transaction import read_record,check_private_backup,tls_record_for
from site_public_policy import eligible


def snapshot(db,slug):
    column="runtime" if db.execute("PRAGMA user_version").fetchone()[0]==6 else "'php' AS runtime"
    row=db.execute("SELECT id,created_at,primary_domain,local_only,state,"+column+" FROM sites WHERE slug=?",(slug,)).fetchone()
    require(row is not None and row[3] in (0,1) and row[4] in ("draft","reserved","active"),"site inexistente ou invalido")
    site=SiteSpec(slug,row[2],local=bool(row[3]))
    names=tuple(v[0] for v in db.execute("SELECT domain FROM site_domains WHERE site_id=? ORDER BY domain LIMIT 11",(row[0],)))
    target=PublicationTarget(row[0],row[1],site,names,row[5])
    occupied={v[0] for v in db.execute("SELECT domain FROM site_domains WHERE site_id!=?",(row[0],))}
    require(not set(names)&occupied,"dominio ocupado")
    return target,row[4],occupied


def load(slug):
    import bind_site_inventory as inventory
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        db.execute("BEGIN")
        return snapshot(db,slug)


def dns_ready(target,ips,answers):
    if target.site.local:return False
    if set(answers)!=set(target.names):raise ValueError("inventario DNS divergente")
    ready=True
    for name in target.names:
        try:eligible(SiteSpec(target.site.slug,name),ips,answers[name])
        except ValueError:ready=False
    return ready


def hosting_facts(target,state,occupied,ips,answers,*,base=Path("/"),journal_dir=None):
    """Verify exact active HTTP/TLS configuration and root journal identities.

    Read only. This is not a substitute for the adapters' live nonce/certificate
    verification. Refuse incomplete or altered active records rather than
    silently re-publish. A missing TLS journal means only HTTP is ready.
    """
    from site_hosting_plan import match_http_plan
    from site_hosting_tls_plan import plan as tls_plan
    from activate_hosting_tls import contact,verify_certificate
    base=Path(base);journal_dir=Path(journal_dir or base/"var/lib/vps-control-hosting")
    ready=dns_ready(target,ips,answers)
    if state!="active":return ready,False,False
    require(ready and not target.site.local,"site ativo sem DNS verificavel")
    site=target.site;names=list(target.names)
    http=read_record(journal_dir/(site.slug+".json"))
    candidate,_=match_http_plan(site,names,ips,answers,occupied,http,status="active")
    filename="vps-site-"+site.slug+".conf"
    config_key="etc/nginx/sites-available/"+filename
    pool_key="etc/php/8.4/fpm/pool.d/"+filename
    enabled_key="etc/nginx/sites-enabled/"+filename
    require(http=={"slug":site.slug,"domains":candidate["domains"],"status":"active",
                  "enabled":enabled_key,"files":{key:digest(body.encode("ascii")) for key,body in candidate["files"].items()}},
            "diario HTTP divergente")
    check_file(base/pool_key,candidate["files"][pool_key].encode("ascii"))
    check_link(base/enabled_key,base/config_key)
    tls_record=journal_dir/("tls-"+site.slug+".json")
    backup=journal_dir/("tls-"+site.slug+"-http.conf")
    if not os.path.lexists(tls_record):
        require(not os.path.lexists(backup),"backup TLS sem diario; revisar")
        check_file(base/config_key,candidate["files"][config_key].encode("ascii"))
        return ready,True,False
    tls=tls_plan(site,names,ips,answers,occupied,contact=contact())
    record=read_record(tls_record)
    if record in (tls_record_for(tls,"rolled_back"),tls_record_for(tls,"rolled_back_certificate")):
        check_file(base/config_key,tls["original"].encode("ascii"));check_private_backup(backup,tls["original"].encode("ascii"))
        if record["status"]=="rolled_back_certificate":verify_certificate(tls)
        return ready,True,False
    require(record==tls_record_for(tls,"active"),"diario TLS anterior exige revisao")
    check_file(base/config_key,tls["https"].encode("ascii"))
    from site_tls_status import STATE as metadata_state
    metadata_path=metadata_state/(site.slug+".json")
    info=metadata_path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o640 and info.st_size<=4096,"status TLS inseguro")
    import json
    metadata=json.loads(metadata_path.read_text(encoding="utf-8"))
    require(metadata.get("slug")==site.slug and sorted(metadata.get("domains",[]))==sorted(names)
            and type(metadata.get("expires_at")) is int and type(metadata.get("checked_at")) is int,
            "status TLS divergente")
    verified=metadata["expires_at"]>int(time.time())
    if verified:verify_certificate(tls)
    return ready,True,verified


def runtime_facts(target,state,*,registry=None,preparation=None):
    """Prove one runtime or a clean inactive boundary. Unknown partial
    preparation is never treated as a fresh retry. No file/service writes."""
    from site_python_runtime import (STATE,PREPARATION,app_for,check_record,verify_live,
                                     clean_boundary,preparation_record,verify_app,app_paths)
    from site_hosting_transaction import directory
    app=app_for(target)
    registry=Path(registry or STATE);preparation=Path(preparation or PREPARATION)
    marker=registry/(app.site.slug+".json");prep=preparation/(app.site.slug+".json")
    for root in (registry,preparation):
        if os.path.lexists(root):directory(root,private=True)
    if os.path.lexists(prep):
        require(state in {"reserved","active"} and read_record(prep)==preparation_record(target,"prepared"),
                "preparo Python parcial exige revisao")
        from provision_site_account import manifest_path,read_manifest,verify
        account=read_manifest(manifest_path(app.site.slug));verify(app.site,account)
        verify_app(app,account["uid"])
    else:
        paths=app_paths(app)
        require(not os.path.lexists(paths[0]) and not os.path.lexists(paths[-1]),
                "preparo Python sem diario")
    if not os.path.lexists(marker):
        require(state!="active","site Python ativo sem runtime")
        clean_boundary(target);return False
    require(os.path.lexists(prep),"runtime sem preparo comprovado")
    value=read_record(marker)
    if value.get("phase")=="rolled_back":
        require(state=="reserved","rollback Python em site nao reservado")
        check_record(target,value,"rolled_back");clean_boundary(target)
        return False
    require(state in {"reserved","active"} and value.get("phase")=="active","runtime Python incerto")
    require(verify_live(target,value)==app.memory,"runtime Python divergente")
    return True


def python_hosting_facts(target,state,occupied,ips,answers,*,base=Path("/"),journal_dir=None):
    """Read-only proof of exact Python web/TLS state; no PHP pool."""
    from site_python_runtime import app_for
    from site_python_publication import plan
    from site_python_http_transaction import record_for
    from activate_hosting_tls import contact,verify_certificate
    base=Path(base);journal_dir=Path(journal_dir or base/"var/lib/vps-control-hosting")
    ready=dns_ready(target,ips,answers)
    if state!="active":return ready,False,False
    require(ready and not target.site.local,"site ativo sem DNS verificavel")
    site=target.site;names=list(target.names)
    candidate=plan(app_for(target),names,ips,answers,occupied,contact=contact())
    expected=record_for(target,candidate,"active")
    require(read_record(journal_dir/(site.slug+".json"))==expected,"diario HTTP Python divergente")
    config=base/candidate["nginx_file"];link=base/expected["enabled"]
    check_link(link,config)
    tls_record=journal_dir/("tls-"+site.slug+".json")
    backup=journal_dir/("tls-"+site.slug+"-http.conf")
    if not os.path.lexists(tls_record):
        require(not os.path.lexists(backup),"backup TLS sem diario")
        check_file(config,candidate["original"].encode("ascii"))
        return ready,True,False
    record=read_record(tls_record)
    check_private_backup(backup,candidate["original"].encode("ascii"))
    if record in (tls_record_for(candidate,"rolled_back"),tls_record_for(candidate,"rolled_back_certificate")):
        check_file(config,candidate["original"].encode("ascii"))
        if record["status"]=="rolled_back_certificate":verify_certificate(candidate)
        return ready,True,False
    require(record==tls_record_for(candidate,"active"),"diario TLS Python anterior exige revisao")
    check_file(config,candidate["https"].encode("ascii"))
    from site_tls_status import STATE as metadata_state
    metadata_path=metadata_state/(site.slug+".json")
    info=metadata_path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and stat.S_IMODE(info.st_mode)==0o640 and info.st_size<=4096,"status TLS inseguro")
    import json
    metadata=json.loads(metadata_path.read_text(encoding="utf-8"))
    require(metadata.get("slug")==site.slug and sorted(metadata.get("domains",[]))==names
            and type(metadata.get("expires_at")) is int and type(metadata.get("checked_at")) is int,
            "status TLS divergente")
    verified=metadata["expires_at"]>int(time.time())
    if verified:verify_certificate(candidate)
    return ready,True,verified


def inspect(slug):
    import activate_hosting_site as hosting
    from provision_site_account import manifest_path
    target,state,occupied=load(slug)
    account=os.path.lexists(manifest_path(slug))
    if account:hosting.verify_account(target.site)
    runtime_ready=None if target.runtime=="php" else runtime_facts(target,state)
    if target.site.local or state=="draft":dns,http,ssl=False,False,False
    else:
        ips=hosting.read_ips();answers=hosting.dns_answers(target.site,list(target.names))
        facts=hosting_facts if target.runtime=="php" else python_hosting_facts
        dns,http,ssl=facts(target,state,occupied,ips,answers)
    return target,next_stage(target,state,account=account,dns=dns,http=http,ssl=ssl,runtime_ready=runtime_ready)
