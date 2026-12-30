"""Root per-site reserved restore in the dedicated transient unit.

Plan binds current site generation, exact existing scope inodes, immutable
encrypted archive receipt/key, release pair, service proof and cgroup policy.
Apply needs the matching approval and external snapshot; no site publication.
All originals are retained in root-private same-mount directories.
"""
import grp,json,os,pwd,re,stat,subprocess,time
from pathlib import Path
from site_backup_restore_unit import prove_restore,site_path
from site_backup_cgroup import RESTORE_UNIT,check_children,stage_identity,plan_policy,admit
from site_backup_inventory import inspected
from site_backup_maintenance import STORE,HISTORY,ARCHIVES,STAGE,private_storage,exact_folder,free
from site_backup_keyring import system_keyring,cipher_account
from site_backup_quiescence import reserved_boundary,require_only_uid_process,process_start
from site_backup_transaction import digest
from site_backup_restore_pipeline import staged_restore
from site_backup_restore_materialization import materialize_authenticated
from site_backup_restore_promote import promote,matched_scopes,DIR
from site_backup_restore_scope import exchange,directory_identity
from site_backup_restore_transaction import apply,plan
from site_backup_child import APP,PYTHON,spawn,terminate,trusted_entry
from site_backup_pipeline import limits,admission,poll_child,wait_ready,receipt
from site_redis_maintenance import locked,pressure
from site_dependency_maintenance import service_proof
from site_hosting_transaction import require,journal,sync_directory
from site_hosting_tls_transaction import read_record
from site_publication_journal import JOB
from release_compatibility import compatible_pair
from activate_hosting_site import hosting_capacity_inventory,read_ips
from hosting_runtime import available_memory
from site_backup_restore_request import contract
from site_backup_restore_retained import retained
MINIMUM=258
RESTORATIONS=STORE/"restorations"
SHA=re.compile(r"[a-f0-9]{64}\Z")

def material(params,pair):
    contract(params);slug=params["slug"]
    require(pair==compatible_pair(MINIMUM),"release de restauração divergente")
    source=reserved_boundary(slug,params["fingerprint"],scoped_restore=True)
    policy,mount=prove_restore(slug)
    return common_material(params,pair,source,policy,mount,RESTORE_UNIT)

def common_material(params,pair,source,policy,mount,unit):
    # The caller independently proves the exact reserved or active PHP
    # publication and dedicated unit; this only validates archive and scope.
    slug=params["slug"];ident=source["site"]
    require(unit in (RESTORE_UNIT,"/system.slice/vps-control-site-active-restore-worker.service")
            and policy["unit"]==unit,"unidade de restauração divergente")
    store=private_storage();_,selected=inspected(ident,HISTORY,ARCHIVES);archive_id=params["archive_id"]
    require(archive_id in selected,"cópia não pertence ao site")
    item=selected[archive_id];size=item["admitted_bytes"];ring=system_keyring(ident);key=ring.inspect(ident)
    require(key==item["key_id"],"chave de restauração divergente")
    require_only_uid_process(cipher_account(ident)[0])
    root=site_path(slug);fd=os.open(root,DIR)
    try:
        old=retained(root,ident);names=set(os.listdir(fd))-set(old);allowed={"public","data"}|({"app"} if ident["runtime"]!="php" else set())
        if "log" in names:
            from site_log_scope import omit_ephemeral_log
            require(omit_ephemeral_log(fd,ident["uid"],pwd.getpwuid(ident["uid"]).pw_gid),"log inseguro")
            names.remove("log")
        required={"public"}|({"app"} if ident["runtime"]!="php" else set())
        require(required<=names<=allowed,"escopos atuais ou restauração anterior exigem revisão")
        scopes={name:directory_identity(fd,name) for name in sorted(names)}
    finally:os.close(fd)
    plain,_=limits(size);admit(size,plain,check_children({},unit=unit))
    workers,python,optional=hosting_capacity_inventory(read_ips())
    require(pressure()<1.0,"pressão de memória exige aguardar")
    admission(size,available_memory(),free(STAGE),free(ARCHIVES),workers=workers,python_mib=sum(python),optional_mib=optional.total)
    require(free(root)>=size+4*1024*1024,"espaço da restauração insuficiente")
    state={"site":ident,"source":digest(source),"release":digest(pair),"protected":digest(service_proof()),
           "storage":store,"archive":item["receipt"],"key_id":key,"inode":list(item["inode"]),
           "size":item["size"],"admitted":size,"policy":policy,"scopes":scopes,"retained":old}
    return state,mount,ring,source

def run(params,job):
    contract(params);require(type(job) is str and JOB.fullmatch(job),"job inválido")
    slug=params["slug"];archive_id=params["archive_id"]
    if params["action"].endswith("-plan"):
        return locked(job,lambda pair:{"site":slug,"archive_id":archive_id,"approval":digest(material(params,pair)[0])})
    return locked(job,lambda pair:restore(params,job,pair),mutating=True)

def restore(params,job,pair,*,active=None):
    require(params["snapshot"] is True,"snapshot obrigatório")
    state,mount,ring,source=material(params,pair) if active is None else active.material(params,pair)
    unit=state["policy"]["unit"]
    require(digest(state)==params["approval"],"plano de restauração mudou")
    ident=state["site"];slug=ident["slug"];root=site_path(slug);compact=job.replace("-","")
    account=pwd.getpwnam("vps-site-"+slug);ids=(account.pw_uid,account.pw_gid)
    require(ids[0]==ident["uid"],"UID de restauração divergente")
    def confinement(children):
        require(plan_policy(check_children(children,unit=unit),unit)==state["policy"]
                and stage_identity(empty=False)==mount,"isolamento da restauração mudou")
        return True
    def boundary(worker=None):
        source_ok=(digest(reserved_boundary(slug,params["fingerprint"],worker=worker,scoped_restore=True))==state["source"]
                   if active is None else active.paused(state,worker))
        return (source_ok and digest(service_proof())==state["protected"] and private_storage()==state["storage"]
                and retained(root,ident,pending=compact)==state["retained"])
    if not os.path.lexists(RESTORATIONS):RESTORATIONS.mkdir(mode=0o700);sync_directory(STORE)
    exact_folder(RESTORATIONS,0o700)
    entries=list(RESTORATIONS.iterdir());require(len(entries)<64,"histórico de restauração extenso")
    for entry in entries:
        require(re.fullmatch(r"[a-f0-9]{32}",entry.name),"histórico de restauração desconhecido")
        exact_folder(entry,0o700)
        require(read_record(entry/"state.json")["phase"] in ("done","rolled_back"),"restauração anterior exige revisão")
    record=RESTORATIONS/compact;record.mkdir(mode=0o700);sync_directory(RESTORATIONS)
    marker=record/"state.json";row={"version":1,"job":compact,"phase":"preparing","plan":state}
    journal(marker,row,initial=True)
    parent=STAGE/compact;snapshot=parent/"snapshot";parent_id=stage_id=None
    live=candidate_fd=None
    def cleanup():
        if parent_id is None:require(not os.path.lexists(parent),"staging inconclusivo");return
        require(exact_folder(parent,0o711)==parent_id and stage_id is not None
                and exact_folder(snapshot,0o700,ids[0])==stage_id and boundary(),"staging exige revisão")
        proc=spawn(ids,(),[PYTHON,"-I","-B",trusted_entry(APP,"installer/debian/site_backup_cleanup_worker.py"),
                          json.dumps(ident,separators=(",",":")),compact,*map(str,stage_id)],limit=1024*1024)
        try:poll_child(proc,ids[0],deadline=time.monotonic()+45,guard=confinement)
        finally:terminate(proc)
        require(exact_folder(snapshot,0o700,ids[0])==stage_id and not any(snapshot.iterdir()),"staging não retirado")
        snapshot.rmdir();require(exact_folder(parent,0o711)==parent_id,"staging mudou")
        parent.rmdir();require(stage_identity()==mount and boundary(),"limpeza da restauração não comprovada")
    def verify_live(scopes,recovered):
        r,w=os.pipe();proc=None
        try:
            worker=trusted_entry(APP,"installer/debian/site_backup_restore_verify_live.py")
            proc=spawn(ids,(r,),[PYTHON,"-I","-B",worker,json.dumps(ident),compact,json.dumps(recovered),
                                 json.dumps(sorted(scopes)),str(state["admitted"]),str(source["source_device"]),
                                 str(source["source_inode"])],limit=state["admitted"],stdout=subprocess.PIPE)
            os.close(r);r=None
            wait_ready(proc.stdout.fileno(),time.monotonic()+10)
            require(boundary((proc.pid,process_start(Path("/proc")/str(proc.pid)))) and confinement({proc.pid:ids[0]}),
                    "processo de verificação restaurada inconclusivo")
            require(os.write(w,b"1")==1,"prova de verificação interrompida")
            poll_child(proc,ids[0],deadline=time.monotonic()+45,guard=confinement)
            return receipt(proc.stdout.fileno())==recovered and boundary() and confinement({})
        finally:
            if r is not None:os.close(r)
            os.close(w);terminate(proc)
            if proc is not None:proc.stdout.close()
    def original_scopes():
        fd=os.open(root,DIR)
        try:return {name:directory_identity(fd,name) for name in state["scopes"]}==state["scopes"]
        finally:os.close(fd)
    def on_created(wrapper_id,candidate_id):
        journal(record/"candidate-created.json",{"wrapper":list(wrapper_id),"candidate":list(candidate_id)},initial=True)
        return True
    def protect_partial_candidate():
        # A partial site-UID candidate must not become traversable when the
        # original app resumes. Only the exact root-owned wrapper recorded
        # immediately after creation is eligible for this metadata change.
        wrapper=root/(".restore-"+compact);created=record/"candidate-created.json"
        if not os.path.lexists(wrapper):return not os.path.lexists(created)
        saved=read_record(created);require(type(saved) is dict and set(saved)=={"wrapper","candidate"},"candidato parcial incerto")
        mode=stat.S_IMODE(wrapper.lstat().st_mode)
        require(mode in (0o700,0o711) and list(exact_folder(wrapper,mode))==saved["wrapper"],"wrapper parcial divergente")
        candidate=wrapper/"candidate";owner=candidate.lstat().st_uid
        require(owner in (0,ids[0]) and list(exact_folder(candidate,0o700,owner))==saved["candidate"],
                "candidato parcial divergente")
        require(list(wrapper.iterdir())==[candidate],"wrapper parcial contém entradas inesperadas")
        if mode==0o711:wrapper.chmod(0o700);sync_directory(wrapper);sync_directory(root)
        return list(exact_folder(wrapper,0o700))==saved["wrapper"]
    try:
        if active is not None:
            active.prepare(record,compact,state)
            require(active.pause(state) and original_scopes() and boundary(),"pausa de restauração não comprovada")
        parent.mkdir(mode=0o711);parent.chmod(0o711);parent_id=exact_folder(parent,0o711)
        snapshot.mkdir(mode=0o700);os.chown(snapshot,*ids);stage_id=exact_folder(snapshot,0o700,ids[0])
        fd=os.open(ARCHIVES/(params["archive_id"]+".enc"),os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            st=os.fstat(fd)
            require([st.st_dev,st.st_ino]==state["inode"] and st.st_size==state["size"],"arquivo cifrado mudou")
            recovered=staged_restore(ident,compact,state["admitted"],site_ids=ids,ring=ring,keyid=state["key_id"],
                boundary=boundary,cipher_fd=fd,expected=state["archive"],guard=confinement)
        finally:os.close(fd)
        wrapper,candidate,wrapper_before,candidate_id=materialize_authenticated(ident,compact,state["admitted"],recovered,
                boundary=boundary,guard=confinement,**({"on_created":on_created} if active is not None else {}))
        journal(record/"candidate.json",{"wrapper":list(wrapper_before),"candidate":list(candidate_id)},initial=True)
        live=os.open(root,DIR);candidate_fd=os.open(candidate,DIR)
        scopes=promote(live,candidate_fd,ident,ids[1],grp.getgrnam("www-data").gr_gid,guard=lambda:boundary() and confinement({}))
        require({name:item["original"] for name,item in scopes.items()}==state["scopes"],"escopos originais mudaram")
        wrapper.chmod(0o700);require(exact_folder(wrapper,0o700)==wrapper_before,"proteção do original inconclusiva")
        sync_directory(wrapper);sync_directory(root)
        cleanup();parent_id=stage_id=None
        value={"site":ident,"archive_id":params["archive_id"],"manifest_sha256":recovered["manifest_sha256"],
               "fingerprint":params["fingerprint"],"release":state["release"],"protected":state["protected"],"scopes":scopes}
        class Runtime:
            def preflight(self):return value
            def observe(self):return matched_scopes(live,candidate_fd,ident)
            def inactive(self,_):return boundary() and confinement({})
            def protected(self,_):return (exact_folder(wrapper,0o700)==wrapper_before
                    and exact_folder(candidate,0o700)==candidate_id and confinement({}))
            def exchange(self,name,expected):return exchange(live,candidate_fd,name,expected)
            def record(self,data,initial):journal(record/"transaction.json",data,initial=initial)
            def verify_restored(self,_):return verify_live(scopes,recovered)
            def preserve_original(self,_,after):return self.observe()==after and self.protected(value)
        rt=Runtime()
        if active is not None:
            from site_backup_active_restore_scope import Swap
            rt=Swap(value,live,candidate_fd,record,wrapper,candidate,wrapper_before,candidate_id,
                    lambda:boundary(),lambda:confinement({}),lambda _:verify_live(scopes,recovered))
        try:result=apply(rt,compact,digest(plan(value)),confirmed=True,snapshot=True)
        except RuntimeError:
            final=read_record(record/"transaction.json")
            require(final["phase"]=="rolled_back" and rt.observe()==scopes and rt.protected(value),"restauração inconclusiva")
            result={"status":"rolled_back","site":slug,"originals_preserved":True}
        require(result["originals_preserved"] and result["site"]==slug and boundary(),"restauração não comprovada")
        if active is not None:
            after={name:{"original":pair["candidate"],"candidate":pair["original"]} for name,pair in scopes.items()}
            if result["status"]=="done":
                require(rt.observe()==after and rt.protected(value),"escopos restaurados divergentes")
                try:
                    require(active.resume(state) and rt.observe()==after and active.active(state),"publicação restaurada não comprovada")
                except BaseException:
                    # Reverse only if the exact maintenance boundary and
                    # all restored inodes remain provable, never if partly
                    # published or the state of the writer is unknown.
                    require(active.paused(state) and rt.observe()==after and rt.protected(value),"retomada exige revisão")
                    require(rt.reverse_committed(compact,after,scopes) and original_scopes(),"reversão ativa não comprovada")
                    require(active.resume_original(state) and active.active(state),"publicação original não comprovada")
                    result={"status":"rolled_back","site":slug,"originals_preserved":True}
            else:
                require(original_scopes() and active.resume_original(state) and active.active(state),"publicação original não comprovada")
        journal(marker,{**row,"phase":result["status"]})
        return {**result,"archive_id":params["archive_id"]}
    except BaseException:
        if parent_id is not None:
            try:cleanup()
            except BaseException:pass
        if active is not None and active.prepared:
            # Never resume an ambiguous or partially swapped site. Proof of
            # unchanged original inodes is independent of the journal labels.
            try:
                if original_scopes() and not active.active(state):
                    require(protect_partial_candidate(),"candidato parcial exige revisão")
                    require(active.resume_original(state) and active.active(state),"recuperação original falhou")
            except BaseException:pass
        journal(marker,{**row,"phase":"review"});raise
    finally:
        if live is not None:os.close(live)
        if candidate_fd is not None:os.close(candidate_fd)
