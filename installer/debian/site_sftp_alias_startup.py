"""Strict generation-bound startup selection for the future isolated SFTP unit.

Pure contract; does not read or write privileged state or start services.
The root adapter must acquire the existing locks for mutations and supply
independently verified exact lifecycle/process/boot and on-disk proofs.
A restart after a crash never resumes a half-completed grant.
"""
import re
from site_hosting_transaction import require
from site_sftp_alias_assets import names_record,read_names
from site_sftp_login_names import allocate
from site_sftp_mixed_inventory import validate,site_for,projection
from site_sftp_files import manifest
from site_publication_journal import JOB

UUID=re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
RELEASE=re.compile(r"[0-9a-f]{64}\Z")

def canonical_names(records):
    records=validate(records)
    return names_record(records,{r["slug"]:(r["domain"],r["uid"],r["gid"],r["user"]) for r in records})

def transition_names(old,new,previous,host_names,*,select_short=None):
    """Existing logins remain pinned unless an exact site is selected.

    A newly granted site can take its natural short name; an unrelated
    existing site is never renamed. Revocation removes only its mapping.
    """
    old,new=validate(old),validate(new)
    if previous is None:previous=canonical_names(old)
    pinned=read_names(previous,old)
    old_by={r["slug"]:r for r in old};new_by={r["slug"]:r for r in new}
    require(select_short is None or (type(select_short) is str and select_short in new_by),"site de login curto inválido")
    for slug in old_by.keys()&new_by.keys():
        o,n=old_by[slug],new_by[slug]
        require(tuple(o[k] for k in ("domain","uid","gid","user","local"))==
                tuple(n[k] for k in ("domain","uid","gid","user","local")),"geração de conta mudou")
    pinned={slug:item for slug,item in pinned.items() if slug in new_by and not (slug==select_short and item[3]==new_by[slug]["user"])}
    sites=[(site_for(r),r["uid"],r["gid"]) for r in new]
    return names_record(new,allocate(sites,host_names,pinned))

def generation(records,name_map,isolated=None):
    records=validate(records)
    read_names(name_map,records)
    if isolated is None:isolated=name_map!=canonical_names(records)
    require(type(isolated) is bool and (isolated or name_map==canonical_names(records)),"modo de login divergente")
    return {"version":1,"records":records,"names":name_map,"isolated":isolated}

def read_generation(value):
    require(type(value) is dict and set(value)=={"version","records","names","isolated"}
            and type(value["version"]) is int and value["version"]==1,"geração inválida")
    require(value==generation(value["records"],value["names"],value["isolated"]),"geração não canônica")
    return value

def execution(boot,pid,start):
    require(type(boot) is str and UUID.fullmatch(boot) and type(pid) is int and 1<pid<=2147483647
            and type(start) is int and start>0,"identidade do executor inválida")
    return {"boot":boot,"pid":pid,"start":start}

def checked_manifest(value,records):
    # Only canonical file names/modes and digests; no extra state or secrets.
    from site_sftp_plan import mount_unit
    records=validate(records)
    expected={"sshd_config":0o600,"units/vps-control-sftp.service":0o644} if records else {}
    for r in records:
        expected["units/"+mount_unit(site_for(r))[0]]=0o644
        if r["method"]=="key":expected["keys/"+r["user"]]=0o644
    if any(r["method"]=="password" for r in records):
        from site_sftp_auth_policy import PAM_SERVICE
        expected.update({"passwords":0o600,"pam/"+PAM_SERVICE:0o644})
    require(type(value) is dict and set(value)==set(expected),"manifesto de arquivos inválido")
    for name,mode in expected.items():
        row=value[name]
        require(type(row) is dict and set(row)=={"sha256","mode"} and type(row["mode"]) is int
                and row["mode"]==mode and type(row["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}",row["sha256"]),
                "digest ou modo inválido")
    return value

def intent(old,new,job,owner,direction,release,old_manifest,new_manifest):
    old,new=read_generation(old),read_generation(new)
    require(type(job) is str and JOB.fullmatch(job) and old!=new and type(release) is str and RELEASE.fullmatch(release)
            and type(owner) is dict and set(owner)=={"boot","pid","start"} and owner==execution(**owner)
            and direction in ("forward","rollback"),"intenção SFTP inválida")
    return {"version":1,"old":old,"new":new,"job":job,"owner":owner,"direction":direction,"release":release,
            "old_manifest":checked_manifest(old_manifest,old["records"]),"new_manifest":checked_manifest(new_manifest,new["records"])}

def read_intent(value):
    require(type(value) is dict and set(value)=={"version","old","new","job","owner","direction","release","old_manifest","new_manifest"}
            and type(value["version"]) is int and value["version"]==1,"intenção inválida")
    require(value==intent(value["old"],value["new"],value["job"],value["owner"],value["direction"],value["release"],value["old_manifest"],value["new_manifest"]),
            "intenção não canônica")
    return value

def select_startup(committed,registry,release,actual_manifest,hashes,*,pending=None,owner=None,
                   lifecycle=None,stage=None,job=None,forward=None):
    """Return exact generation to project, not authority to start the unit.

    Stable state requires registry agreement. During a deliberate switch
    the canonical lifecycle and exact staged projection must agree, with
    current boot/PID/start proof from the existing locked transaction owner.
    Missing, interrupted, stale, forbidden or mixed state refuses startup.
    The stage uses the canonical file-manifest already created by the
    lifecycle (password digest only, never credential contents).
    """
    committed=read_generation(committed);registry=validate(registry)
    require(type(release) is str and RELEASE.fullmatch(release),"revisão de execução divergente")
    if pending is None:
        require(owner is None and lifecycle is None and stage is None and job is None and forward is None
                and committed["records"]==registry,"registro confirmado divergente")
        selected=committed
    else:
        pending=read_intent(pending);old,new=pending["old"],pending["new"]
        require(committed in (old,new) and pending["release"]==release
                and owner==pending["owner"] and job==pending["job"],"transação sem executor atual")
        require(type(lifecycle) is dict and set(lifecycle)=={"status","old","new"}
                and lifecycle=={"status":"preparing","old":old["records"],"new":new["records"]},
                "transação não está em execução")
        require(registry in (old["records"],new["records"]),"registro em transação divergente")
        if pending["direction"]=="forward":
            selected,before,after=new,pending["old_manifest"],pending["new_manifest"]
        else:
            selected,before,after=old,pending["new_manifest"],pending["old_manifest"]
        exact=stage=={"status":"staged","old":before,"new":after} and forward is None
        if pending["direction"]=="rollback" and stage=={"status":"source_verified","old":after,"new":after}:
            # Forward never changed the protected projection, or apply's
            # own exact rollback completed before the service was started.
            exact=forward in ("unstarted",{"status":"rolled_back","old":after,"new":before})
        require(exact and after==actual_manifest,"projeção staged não corresponde à intenção/disco")
    require(bool(selected["records"]),"daemon sem site")
    require(manifest(projection(selected["records"],hashes,alias=selected["isolated"]))==actual_manifest,
            "projeção canônica não comprovada")
    return selected
