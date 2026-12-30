"""Explicit two-phase setup: account/store, then site key in no-swap worker.

Private storage remains inside the existing managed hosting boundary.
A partial setup is preserved for administrative review. No package/service
activation, host swap mutation, key rotation, or implicit site publication.
"""
import grp,os,pwd,re,subprocess,tempfile
from pathlib import Path
from site_backup_keyring import ROOT as KEYS,CIPHER,system_keyring,cipher_account,generation
from site_backup_maintenance import STORE,HISTORY,ARCHIVES,exact_folder,dedicated_context
from site_backup_quiescence import require_only_uid_process
from site_backup_metadata import metadata_boundary
from site_backup_transaction import digest
from site_hosting_transaction import require,journal,sync_directory
from site_redis_maintenance import locked
from site_dependency_maintenance import service_proof
from site_publication_journal import JOB
from site_hosting_tls_transaction import read_record
from release_compatibility import compatible_pair
BASE=STORE.parent
SETUP=BASE/"site-backup-setup"
RETIRED=BASE/"site-backup-retired"
LEGACY=tuple(Path(x) for x in ("/var/lib/vps-control-site-backups","/var/lib/vps-control-site-backup-keys",
        "/var/lib/vps-control-site-backup-preparation","/etc/tmpfiles.d/vps-control-site-backup.conf"))
MINIMUM=254
SHA=re.compile(r"[a-f0-9]{64}\Z")
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}

def absent(path):return not os.path.lexists(path)
def account_absent():
    for lookup in (pwd.getpwnam,grp.getgrnam):
        try:lookup(CIPHER)
        except KeyError:continue
        return False
    return True

def existing(site):
    for folder in (STORE,HISTORY,ARCHIVES,KEYS,SETUP,RETIRED):exact_folder(folder,0o700)
    uid,_=cipher_account(site);require_only_uid_process(uid)
    return True

def check_history():
    if absent(SETUP):return
    exact_folder(SETUP,0o700)
    entries=list(SETUP.iterdir());require(0<len(entries)<64,"histórico de preparo inconclusivo")
    initial=0
    for entry in entries:
        require(re.fullmatch(r"[a-f0-9]{32}\.json",entry.name),"preparo anterior exige revisão")
        value=read_record(entry)
        require(type(value) is dict and set(value)=={"phase","plan"} and value["phase"]=="done",
                "preparo anterior exige revisão")
        plan=value["plan"]
        require(type(plan) is dict and set(plan)=={"version","operation","site","source","release","services","confinement"}
                and plan["version"]==1 and plan["operation"] in ("initialize","key")
                and type(plan["site"]) is dict and all(type(plan[k]) is str and SHA.fullmatch(plan[k]) for k in ("source","release","services")),
                "recibo de preparo divergente")
        if plan["operation"]=="initialize":
            initial+=1;require(plan["confinement"] is None,"recibo inicial divergente")
        else:require(type(plan["confinement"]) is dict,"recibo de chave sem isolamento")
    require(initial==1,"preparo inicial não comprovado")
def material(site_slug,fingerprint,pair,operation):
    require(pair==compatible_pair(MINIMUM),"release de backup divergente")
    exact_folder(BASE,0o700)
    require(all(absent(path) for path in LEGACY),"armazenamento anterior exige revisão")
    source=metadata_boundary(site_slug,fingerprint);site=source["site"]
    check_history()
    if operation=="initialize":
        require(all(absent(p) for p in (STORE,HISTORY,ARCHIVES,KEYS,SETUP,RETIRED)) and account_absent(),
                "preparo parcial ou existente exige revisão")
        policy=None
    else:
        require(operation=="key" and existing(site),"preparo de backup não comprovado")
        policy,_=dedicated_context(65536)
        require(absent(KEYS/(generation(site)+".key")),"chave já existe; não será substituída")
    return {"version":1,"operation":operation,"site":site,"source":digest(source),
            "release":digest(pair),"services":digest(service_proof()),"confinement":policy}

def plan(slug,fingerprint,job,operation):
    require(type(job) is str and JOB.fullmatch(job),"job inválido")
    def operation_plan(pair):
        state=material(slug,fingerprint,pair,operation)
        return {"site":slug,"operation":operation,"approval":digest(state)}
    return locked(job,operation_plan)

def initialize(site):
    require(account_absent(),"conta de cifra já existe")
    for p in (STORE,HISTORY,ARCHIVES,KEYS,RETIRED):
        require(absent(p),"armazenamento existente exige revisão")
        p.mkdir(mode=0o700);sync_directory(p.parent)
    with tempfile.NamedTemporaryFile(dir=SETUP,prefix=".sysusers-",mode="w",encoding="ascii",delete=False) as file:
        path=Path(file.name)
        file.write(f'u {CIPHER} - "VPS Control backup cipher" /nonexistent /usr/sbin/nologin\n')
        file.flush();os.fchmod(file.fileno(),0o600);os.fsync(file.fileno())
    try:
        for dry in (True,False):
            args=["/usr/bin/systemd-sysusers"]+(["--dry-run"] if dry else [])+[str(path)]
            subprocess.run(args,check=True,env=ENV,timeout=30,capture_output=True)
    finally:path.unlink(missing_ok=True)
    require(existing(site),"preparo não comprovado")

def apply(slug,fingerprint,job,operation,approved,*,confirmed=False,snapshot=False):
    require(confirmed is True and snapshot is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and SHA.fullmatch(approved),"confirmação de preparo obrigatória")
    def action(pair):
        state=material(slug,fingerprint,pair,operation);site=state["site"]
        require(digest(state)==approved,"plano de preparo mudou")
        if operation=="initialize":SETUP.mkdir(mode=0o700);sync_directory(BASE)
        exact_folder(SETUP,0o700)
        record=SETUP/(job.replace("-","")+".json");row={"plan":state,"phase":"preparing"}
        journal(record,row,initial=True)
        try:
            if operation=="initialize":initialize(site)
            else:
                require(existing(site),"preparo divergente")
                # Entire key generation and hash stay inside dedicated cgroup.
                policy,_=dedicated_context(65536);require(policy==state["confinement"],"isolamento mudou")
                ring=system_keyring(site);keyid=ring.create(site,confirmed=True)
                require(ring.inspect(site)==keyid and existing(site),"chave não comprovada")
            require(digest(metadata_boundary(slug,fingerprint))==state["source"]
                    and digest(service_proof())==state["services"],"fronteira de preparo mudou")
            journal(record,{**row,"phase":"done"})
            return {"site":slug,"operation":operation,"status":"done"}
        except BaseException as error:
            journal(record,{**row,"phase":"review"})
            raise RuntimeError("preparo de backup exige revisão") from error
    return locked(job,action,mutating=True)
