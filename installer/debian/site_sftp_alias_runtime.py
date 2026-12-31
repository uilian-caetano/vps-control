"""Root-only read-side adapter for the isolated SFTP daemon startup.

This does not start a service, take over an existing user or mutate site data.
It reconstructs the exact startup material from durable generation state,
native locks, the installed release/tree, canonical files and live accounts.
"""
import grp,hashlib,json,os,pwd,subprocess,time
from pathlib import Path
from site_hosting_transaction import require,directory
from site_sftp_alias_store import Store
from site_sftp_alias_startup import select_startup
from site_sftp_alias_assets import assets
from site_sftp_alias_lock_proof import prove
from site_sftp_identity import STATE,live_identity
from site_sftp_mixed_store import read_registry
from site_sftp_mixed_inventory import projection
from site_sftp_mixed_files import verify_actual
from site_sftp_password_store import read as read_passwords
from site_sftp_files import manifest
from site_sftp_store import read_bytes
from site_sftp_mixed_lifecycle import verify_identities,CONFIG,UNITS,PAM
from site_sftp_identity_projection import account_current
from site_publication_journal import JOB
from release_compatibility import APP,MANIFEST,root_json
from panel_release import tree

NSS=b"passwd: files\ngroup: files\nshadow: files\ngshadow: files\ninitgroups: files\nhosts: files\nservices: files\nnetgroup: files\n"

def release_identity():
    # Use the actual installed release manifest rather than a label or
    # an environment-supplied revision. SHA-256 pins the exact tree and units.
    current=root_json(MANIFEST)
    require(set(current)=={"app","units"} and tree(APP)==current["app"],"release ativa divergente")
    return hashlib.sha256(json.dumps(current,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()

def forward_proof(child):
    forward=Path(child)/"forward"
    if not os.path.lexists(forward):return "unstarted"
    directory(forward,private=True)
    marker=forward/"transaction.json"
    if not os.path.lexists(marker):
        require({p.name for p in forward.iterdir()}<= {"sshd_config"},"stage anterior incerto")
        if (forward/"sshd_config").exists():read_bytes(forward/"sshd_config",0o600)
        return "unstarted"
    return json.loads(read_bytes(marker,0o600,512*1024))

def history_proof(state,pending):
    folder=Path(state)/"transactions";directory(folder,private=True)
    rows=list(folder.iterdir());require(len(rows)<=1024,"histórico SFTP extenso")
    active=None;stage=None;forward=None
    for child in rows:
        require(JOB.fullmatch(child.name),"histórico SFTP inválido");directory(child,private=True)
        row=json.loads(read_bytes(child/"lifecycle.json",0o600,512*1024))
        require(type(row) is dict and set(row)=={"status","old","new"},"diário SFTP inválido")
        if pending is not None and child.name==pending["job"]:
            require(active is None and row["status"]=="preparing","transação de login incompleta")
            sub=child/pending["direction"];directory(sub,private=True)
            stage=json.loads(read_bytes(sub/"transaction.json",0o600,512*1024));active=row
            if pending["direction"]=="rollback" and stage.get("status")=="source_verified":forward=forward_proof(child)
        else:require(row["status"] in ("done","rolled_back"),"operação SFTP anterior exige revisão")
    require((pending is None)==(active is None),"diário de login não localizado")
    return active,stage,forward

def query_account(user):
    env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}
    def run(command,flag):
        return subprocess.run([command,flag,user],check=True,timeout=5,capture_output=True,text=True,env=env).stdout
    return account_current(user,run("/usr/bin/passwd","-S"),run("/usr/bin/chage","-l"))

def material():
    require(os.geteuid()==0,"requer root")
    store=Store(STATE,lambda:False)
    snapshot=store.read();require(snapshot is not None,"geração SFTP ausente")
    committed,pending=snapshot["committed"],snapshot["pending"]
    release=release_identity();registry=read_registry(STATE)
    active,stage,forward=history_proof(STATE,pending)
    owner=None;job=None
    if pending is not None:
        owner=pending["owner"];job=pending["job"];require(prove(owner) is True,"travas de login não comprovadas")
        selected=pending["new"] if pending["direction"]=="forward" else pending["old"]
    else:selected=committed
    records=selected["records"]
    require(selected["isolated"] and records,"serviço de namespace não autorizado")
    # Read the one current canonical password file only after exact
    # generation selection; verify all managed config/units and live sites.
    verify_identities(records,live_identity)
    from site_sftp_identity import check_mount
    from site_sftp_mixed_inventory import site_for
    for row in records:check_mount(site_for(row))
    hashes=read_passwords(CONFIG,records)
    verify_actual(CONFIG,UNITS,PAM,records,hashes,alias=True)
    actual=manifest(projection(records,hashes,alias=True))
    proof=select_startup(committed,registry,release,actual,hashes,pending=pending,owner=owner,
                         lifecycle=active,stage=stage,job=job,forward=forward)
    require(proof==selected,"geração de partida divergente")
    passwd=[tuple(row) for row in pwd.getpwall()]
    groups=[(row.gr_name,row.gr_passwd,row.gr_gid,tuple(row.gr_mem)) for row in grp.getgrall()]
    locked={row["user"] for row in records if query_account(row["user"])}
    files,_=assets(records,hashes,selected["names"],passwd,groups,locked,day=int(time.time())//86400)
    files["nsswitch.conf"]=(NSS,0o644)
    # Fail closed if source state changes while deriving the private data.
    verify_identities(records,live_identity)
    verify_actual(CONFIG,UNITS,PAM,records,hashes,alias=True)
    require(store.read()==snapshot and read_registry(STATE)==registry and release_identity()==release
            and history_proof(STATE,pending)==(active,stage,forward)
            and (pending is None or prove(owner) is True),"origem de login mudou")
    return files,selected
