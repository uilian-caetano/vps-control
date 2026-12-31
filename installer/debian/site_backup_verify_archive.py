"""Reserved-site archive list and authenticated recovery rehearsal.

No live site data is modified and no decrypted bytes are returned. Restore
staging exists only in the private no-swap worker and is cleaned by site UID.
An actual restore is a separate explicit, journaled transaction.
"""
import os,pwd,re,stat,time
from pathlib import Path
from site_backup_inventory import inventory,inspected
from site_backup_maintenance import STORE,HISTORY,ARCHIVES,STAGE,private_storage,dedicated_context,exact_folder
from site_backup_keyring import system_keyring,cipher_account
from site_backup_quiescence import reserved_boundary,require_only_uid_process
from site_backup_metadata import metadata_boundary
from site_backup_transaction import digest
from site_backup_cgroup import stage_identity,check_children,plan_policy
from site_backup_restore_pipeline import staged_restore
from site_backup_pipeline import poll_child
from site_backup_child import APP,PYTHON,spawn,terminate,trusted_entry
from site_hosting_transaction import require,journal,sync_directory
from site_redis_maintenance import locked
from site_dependency_maintenance import service_proof
from site_publication_journal import JOB
from site_hosting_tls_transaction import read_record
from release_compatibility import compatible_pair
MINIMUM=256
SHA=re.compile(r"[a-f0-9]{64}\Z")
VERIFY=STORE/"verification"

def list_archives(slug,fingerprint,job):
    require(type(job) is str and JOB.fullmatch(job),"job inválido")
    def action(pair):
        require(pair==compatible_pair(MINIMUM),"release de backup divergente")
        source=metadata_boundary(slug,fingerprint)
        private_storage()
        return inventory(source["site"],HISTORY,ARCHIVES)
    return locked(job,action)

def material(slug,fingerprint,archive_id,pair):
    require(pair==compatible_pair(MINIMUM) and type(archive_id) is str and SHA.fullmatch(archive_id),"arquivo de backup inválido")
    source=reserved_boundary(slug,fingerprint);site=source["site"]
    destination=private_storage()
    _,selected=inspected(site,HISTORY,ARCHIVES)
    require(archive_id in selected,"arquivo não pertence a este site")
    item=selected[archive_id];receipt=item["receipt"];admitted=item["admitted_bytes"]
    policy,mount=dedicated_context(admitted)
    ring=system_keyring(site);keyid=ring.inspect(site)
    require(keyid==item["key_id"],"chave de recuperação divergente")
    cipher_uid,_=cipher_account(site);require_only_uid_process(cipher_uid)
    state={"site":site,"source":digest(source),"release":digest(pair),"protected":digest(service_proof()),
            "destination":destination,"archive":receipt,"key_id":keyid,"inode":list(item["inode"]),
            "size":item["size"],"admitted":admitted,"policy":policy}
    return state,mount,ring

def verify_plan(slug,fingerprint,archive_id,job):
    require(type(job) is str and JOB.fullmatch(job),"job inválido")
    return locked(job,lambda pair:{"site":slug,"archive_id":archive_id,"approval":digest(material(slug,fingerprint,archive_id,pair)[0])})

def verify_apply(slug,fingerprint,archive_id,job,approved,*,confirmed=False,snapshot=False):
    require(confirmed is True and snapshot is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and SHA.fullmatch(approved),"confirmação de verificação obrigatória")
    compact=job.replace("-","")
    def action(pair):
        state,mount,ring=material(slug,fingerprint,archive_id,pair)
        require(digest(state)==approved,"plano de verificação mudou")
        ident=state["site"];account=pwd.getpwnam("vps-site-"+slug)
        require(account.pw_uid==ident["uid"],"UID divergente")
        site_ids=(account.pw_uid,account.pw_gid)
        def confinement(children):
            require(plan_policy(check_children(children))==state["policy"] and stage_identity(empty=False)==mount,
                    "isolamento de verificação mudou")
            return True
        def boundary(worker=None):
            return (digest(reserved_boundary(slug,fingerprint,worker=worker))==state["source"]
                    and digest(service_proof())==state["protected"] and private_storage()==state["destination"])
        if not os.path.lexists(VERIFY):VERIFY.mkdir(mode=0o700);sync_directory(STORE)
        exact_folder(VERIFY,0o700)
        rows=list(VERIFY.iterdir());require(len(rows)<64,"histórico de verificação extenso")
        for path in rows:
            require(re.fullmatch(r"[a-f0-9]{32}\.json",path.name) and read_record(path).get("phase")=="done",
                    "verificação anterior exige revisão")
        marker=VERIFY/(compact+".json");row={"version":1,"job":compact,"phase":"preparing","plan":state}
        journal(marker,row,initial=True)
        parent=STAGE/compact;snapshot_path=parent/"snapshot"
        parent_id=stage_id=None;verified=False
        def cleanup():
            if parent_id is None:require(not os.path.lexists(parent),"staging inconclusivo");return
            require(exact_folder(parent,0o711)==parent_id and stage_id is not None
                    and exact_folder(snapshot_path,0o700,site_ids[0])==stage_id and boundary(),
                    "staging exige revisão")
            confinement({})
            proc=spawn(site_ids,(),[PYTHON,"-I","-B",trusted_entry(APP,"installer/debian/site_backup_cleanup_worker.py"),
                       __import__("json").dumps(ident,separators=(",",":")),compact,*map(str,stage_id)],limit=1024*1024)
            try:poll_child(proc,site_ids[0],deadline=time.monotonic()+45,guard=confinement)
            finally:terminate(proc)
            require(exact_folder(snapshot_path,0o700,site_ids[0])==stage_id and not any(snapshot_path.iterdir()),"staging não retirado")
            snapshot_path.rmdir();require(exact_folder(parent,0o711)==parent_id,"staging mudou")
            parent.rmdir();require(stage_identity()==mount and boundary(),"limpeza não comprovada")
        try:
            parent.mkdir(mode=0o711);parent.chmod(0o711);parent_id=exact_folder(parent,0o711)
            snapshot_path.mkdir(mode=0o700);os.chown(snapshot_path,*site_ids);stage_id=exact_folder(snapshot_path,0o700,site_ids[0])
            fd=os.open(ARCHIVES/(archive_id+".enc"),os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:
                info=os.fstat(fd)
                require([info.st_dev,info.st_ino]==state["inode"] and info.st_size==state["size"],"arquivo cifrado mudou")
                receipt=staged_restore(ident,compact,state["admitted"],site_ids=site_ids,ring=ring,keyid=state["key_id"],
                              boundary=boundary,cipher_fd=fd,expected=state["archive"],guard=confinement)
                require(receipt["manifest_sha256"]==state["archive"]["manifest_sha256"],"manifesto divergente")
                verified=True
            finally:os.close(fd)
            cleanup()
            journal(marker,{**row,"phase":"done"})
            return {"status":"verified","site":slug,"archive_id":archive_id,"live_unchanged":True}
        except BaseException as exc:
            if not verified:
                try:cleanup()
                except BaseException:pass
            journal(marker,{**row,"phase":"review"})
            raise RuntimeError("verificação exige revisão; original preservado") from exc
    return locked(job,action,mutating=True)
