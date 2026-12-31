"""Memory-only friendly SFTP startup asset plan.

Registry and disk credential store stay canonical. The projected password
file contains bcrypt hashes only and MUST only exist in the daemon's
root-private volatile namespace (never JSON, logs, transaction or backup).
No calls that read or modify the host filesystem are made here.
"""
import hashlib
from site_sftp_identity_projection import project
from site_sftp_login_names import allocate,candidate_config,proposal
from site_sftp_mixed_inventory import validate,site_for,render,credential_digest
from site_sftp_auth_policy import password_hash
from site_hosting_transaction import require

def digest(value):return hashlib.sha256(value).hexdigest()

def names_record(records,selected):
    records=validate(records)
    require(type(selected) is dict and set(selected)=={r["slug"] for r in records},"nomes SFTP incompletos")
    values=[];used=set()
    for r in records:
        name=selected[r["slug"]]
        require(type(name) is tuple and len(name)==4 and name[:3]==(r["domain"],r["uid"],r["gid"]),"nome SFTP vinculado a geração divergente")
        require(type(name[3]) is str and name[3] in {r["user"],proposal(site_for(r))} and name[3] not in used,"login SFTP inválido ou duplicado")
        used.add(name[3])
        values.append({"slug":r["slug"],"domain":r["domain"],"uid":r["uid"],"gid":r["gid"],"login":name[3]})
    return {"version":1,"names":values}

def read_names(record,records):
    require(type(record) is dict and set(record)=={"version","names"} and type(record["version"]) is int and record["version"]==1
            and type(record["names"]) is list and len(record["names"])<=100,"registro de nomes inválido")
    selected={}
    for item in record["names"]:
        require(type(item) is dict and set(item)=={"slug","domain","uid","gid","login"} and type(item["slug"]) is str
                and item["slug"] not in selected,"registro de nome inválido")
        selected[item["slug"]]=(item["domain"],item["uid"],item["gid"],item["login"])
    require(names_record(records,selected)==record,"registro de nomes não canônico")
    return selected

def assets(records,canonical_hashes,record,passwd,groups,locked,*,day,port=2222):
    records=validate(records)
    require(bool(records),"daemon sem sites")
    # Reuse existing validation, canonical key paths and password digests.
    render(records,canonical_hashes)
    selected=read_names(record,records)
    sites=[(site_for(r),r["uid"],r["gid"]) for r in records]
    require(allocate(sites,{row[0] for row in passwd},selected)==selected,"nome SFTP mudou")
    identities=project(sites,selected,passwd,groups,locked,day=day)
    entries=[(site,r["method"]) for (site,_,_),r in zip(sites,records)]
    config=candidate_config(entries,selected,port=port).encode("ascii")
    builds={name:(text.encode("ascii"),0o600 if name in {"shadow","gshadow"} else 0o644) for name,text in identities.items()}
    builds["sshd_config"]=(config,0o600)
    passwords={}
    for r in records:
        if r["method"]=="password":
            value=canonical_hashes[r["user"]]
            require(credential_digest(value)==r["credential_sha256"],"credencial alterada")
            name=selected[r["slug"]][3]
            require(name not in passwords,"login de senha duplicado")
            passwords[name]=password_hash(value)
    if passwords:
        builds["passwords"]=("".join(f"{name}:{value}\n" for name,value in sorted(passwords.items())).encode("ascii"),0o600)
    # Only non-secret digests for proof. Credential digests already exist in
    # the canonical root registry; do not expose additional hash material.
    manifest={"version":1,"names":record,"files":{name:{"sha256":digest(body),"mode":mode}
                for name,(body,mode) in builds.items() if name!="passwords"},
              "password_projection":bool(passwords)}
    return builds,manifest
