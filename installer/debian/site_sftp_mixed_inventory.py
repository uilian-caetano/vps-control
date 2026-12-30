"""Inert versioned SFTP credential inventory and private projection.

Prior version-1 records and projections remain exactly key-only; parsing
never migrates disk state. New password entries contain only a digest of an
independently stored bcrypt hash. Neither plaintext nor the bcrypt hash
belongs in the registry, status or lifecycle JSON. A future privileged
transaction must separately prove protected credential files and PAM.
"""
import hashlib
import re
from site_specs import SiteSpec
from site_sftp_registry import entry as legacy_entry,validate as legacy_validate,render as legacy_render,unit_for
from site_sftp_plan import mount_unit
from site_sftp_auth_policy import config,password_file,password_hash,pam_config,PAM_SERVICE
from site_hosting_transaction import require

IDENTITY={"slug","domain","local","user","uid","gid"}
KEY_FIELDS=IDENTITY|{"method","key","fingerprint"}
PASSWORD_FIELDS=IDENTITY|{"method","credential_sha256"}


def identity(site,uid,gid):
    require(isinstance(site,SiteSpec) and type(site.local) is bool and type(uid) is int and type(gid) is int
            and 100<=uid<=2147483647 and 100<=gid<=2147483647,"identidade SFTP invalida")
    return {"slug":site.slug,"domain":site.domain,"local":site.local,"user":site.user,"uid":uid,"gid":gid}


def credential_digest(value):
    return hashlib.sha256(password_hash(value).encode("ascii")).hexdigest()


def entry(site,uid,gid,method,credential):
    if method=="key":return {**legacy_entry(site,uid,gid,credential),"method":"key"}
    require(method=="password","metodo SFTP invalido")
    return {**identity(site,uid,gid),"method":"password","credential_sha256":credential_digest(credential)}


def site_for(record):
    require(isinstance(record,dict) and type(record.get("local")) is bool,"registro SFTP invalido")
    return SiteSpec(record["slug"],record["domain"],local=record["local"])


def validate(records):
    require(isinstance(records,list) and len(records)<=100,"inventario SFTP invalido")
    for r in records:
        require(isinstance(r,dict) and set(r) in (KEY_FIELDS,PASSWORD_FIELDS),"registro SFTP invalido")
        site=site_for(r)
        if r.get("method")=="key":
            require(set(r)==KEY_FIELDS and r==entry(site,r["uid"],r["gid"],"key",r["key"]),"chave SFTP divergente")
        else:
            require(set(r)==PASSWORD_FIELDS and r.get("method")=="password"
                    and isinstance(r["credential_sha256"],str) and re.fullmatch("[a-f0-9]{64}",r["credential_sha256"])
                    and {k:r[k] for k in IDENTITY}==identity(site,r["uid"],r["gid"]),
                    "registro de senha SFTP divergente")
    for field in ("slug","domain","user","uid","gid"):
        require(len({r[field] for r in records})==len(records),"identidade SFTP duplicada")
    for mode,field in (("key","fingerprint"),("password","credential_sha256")):
        values=[r[field] for r in records if r["method"]==mode]
        require(len(values)==len(set(values)),"credencial SFTP duplicada")
    return sorted(records,key=lambda r:r["slug"])


def decode(value):
    require(isinstance(value,dict) and set(value)=={"version","records"} and type(value["version"]) is int,
            "registro SFTP invalido")
    if value["version"]==1:
        old=legacy_validate(value["records"])
        require(old==value["records"],"registro legado nao canonico")
        return [{**r,"method":"key"} for r in old]
    require(value["version"]==2,"versao SFTP invalida")
    records=validate(value["records"])
    require(records==value["records"] and any(r["method"]=="password" for r in records),"registro misto nao canonico")
    return records


def encode(records):
    records=validate(records)
    if any(r["method"]=="password" for r in records):
        return {"version":2,"records":records}
    # Same v1 shape even after all password accounts are explicitly revoked.
    return {"version":1,"records":legacy_validate([{k:v for k,v in r.items() if k!="method"} for r in records])}


def change(records,site,uid,gid,method=None,credential=None):
    records=validate(records);expected=identity(site,uid,gid)
    existing=next((r for r in records if r["slug"]==site.slug),None)
    if existing:require({k:existing[k] for k in IDENTITY}==expected,"identidade mudou; revisao necessaria")
    require((method is None)==(credential is None),"metodo/credencial divergente")
    result=[r for r in records if r["slug"]!=site.slug]
    if method is not None:result.append(entry(site,uid,gid,method,credential))
    return validate(result)


def render(records,hashes):
    """Exact root-only candidate; caller is responsible for actual mutation."""
    records=validate(records)
    selected={r["user"]:r["credential_sha256"] for r in records if r["method"]=="password"}
    require(isinstance(hashes,dict) and set(hashes)==set(selected),"inventario de senhas divergente")
    for user,value in hashes.items():require(credential_digest(value)==selected[user],"hash SFTP divergente")
    if not selected:
        return legacy_render(encode(records)["records"])
    sites=[site_for(r) for r in records];choices=[(site,r["method"]) for site,r in zip(sites,records)]
    return {"config":config(choices),"unit":unit_for(sites),
            "keys":{r["user"]:r["key"]+"\n" for r in records if r["method"]=="key"},
            "mounts":dict(mount_unit(site) for site in sites),
            "passwords":password_file(choices,hashes),"pam":pam_config()}


def projection(records,hashes,*,alias=False):
    require(type(alias) is bool,"modo de unidade inválido")
    plan=render(records,hashes)
    if plan is None:return {}
    if alias:
        from site_sftp_alias_unit import isolated_unit
        plan["unit"]=isolated_unit([site_for(r) for r in validate(records)])
    files={"sshd_config":(plan["config"].encode("ascii"),0o600),
           "units/vps-control-sftp.service":(plan["unit"].encode("ascii"),0o644)}
    files.update({"keys/"+user:(key.encode("ascii"),0o644) for user,key in plan["keys"].items()})
    files.update({"units/"+name:(unit.encode("ascii"),0o644) for name,unit in plan["mounts"].items()})
    if "passwords" in plan:
        files["passwords"]=(plan["passwords"].encode("ascii"),0o600)
        files["pam/"+PAM_SERVICE]=(plan["pam"].encode("ascii"),0o644)
    return files
