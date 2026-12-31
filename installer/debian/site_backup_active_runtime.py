"""Active PHP backup adapter in a dedicated no-swap service.

Parent proves native Certbot locks held throughout. Child independently holds
the existing maintenance/account locks. No DNS/certificate/site-data writes.
An explicitly approved downtime window is required; exact publication pause
is reversible and the old runtime must be resumed before publishing archives.
"""
import grp,json,os,pwd,socket,ssl,stat,time
from pathlib import Path
from site_backup_active_boundary import material as source_material
from site_backup_active_locks import prove as native_proof
from site_backup_active_maintenance import Maintenance,syntax
from site_backup_active_unit import prove_active_unit,mount_proof
from site_backup_cgroup import ACTIVE_UNIT,check_children,stage_identity,plan_policy,admit
from site_backup_maintenance import Runtime,private_storage,exact_folder,free,file_identity,check_history,STAGE,ARCHIVES
from site_backup_keyring import system_keyring,cipher_account
from site_backup_quiescence import require_only_uid_process
from site_backup_transaction import digest,plan,backup,extended_sqlite_supported
from site_backup_pipeline import limits,admission,capture
from site_backup_child import APP
from site_hosting_transaction import require,journal
from site_redis_maintenance import locked,pressure
from site_dependency_maintenance import service_proof
from activate_hosting_site import hosting_capacity_inventory,read_ips,reload_services
from activate_hosting_tls import verify_certificate,addresses
from hosting_runtime import available_memory
from site_publication_journal import JOB
from release_compatibility import compatible_pair
from site_specs import SiteSpec
MINIMUM=260

def material(slug,fingerprint,size,pair,proof):
    require(pair==compatible_pair(MINIMUM),"release de backup ativo divergente")
    policy,mount=prove_active_unit()
    source,http=source_material(slug,fingerprint,native_locks_proven=lambda:native_proof(proof))
    ident=source["site"];ring=system_keyring(ident);key=ring.inspect(ident)
    cipher=cipher_account(ident);require_only_uid_process(cipher[0])
    plain,_=limits(size);admit(size,plain,check_children({},unit=ACTIVE_UNIT))
    workers,python,optional=hosting_capacity_inventory(read_ips())
    require(pressure()<1.0,"pressão de memória exige aguardar")
    admission(size,available_memory(),free(STAGE),free(ARCHIVES),workers=workers,python_mib=sum(python),optional_mib=optional.total)
    state={"site":ident,"release":digest({"pair":pair,"confinement":policy}),"services":digest(service_proof()),
           "source":digest(source),"key_id":key,"destination":private_storage(),"admitted_bytes":size,"dedicated_cipher_uid":cipher[0]}
    require(native_proof(proof),"locks de renovação mudaram")
    return state,source,http,ring,policy,mount

def published_runtime_health(slug,http):
    # No request to user application and no PHP file created. Require the
    # exact managed FPM socket and TLS handshake certificate after reload.
    spec=SiteSpec(slug,"backup.example.net");sock=Path(spec.socket)
    www=pwd.getpwnam("www-data");deadline=time.monotonic()+12
    while True:
        try:
            i=sock.lstat()
            if stat.S_ISSOCK(i.st_mode) and i.st_uid==www.pw_uid and i.st_gid==www.pw_gid and stat.S_IMODE(i.st_mode)==0o600:break
        except FileNotFoundError:pass
        require(time.monotonic()<deadline,"socket PHP não retomado");time.sleep(.25)
    tls=http["tls"]
    if tls is not None:
        import hashlib
        expected=verify_certificate(tls);context=ssl.create_default_context()
        for host in addresses(tls):
            for domain in tls["domains"]:
                with socket.create_connection((host,443),timeout=3) as raw:
                    with context.wrap_socket(raw,server_hostname=domain) as conn:
                        require(hashlib.sha256(conn.getpeercert(binary_form=True)).digest()==expected,"certificado do site divergente")
    return True

def maintenance_health(http):
    import hashlib,ipaddress
    from http.client import HTTPResponse,HTTPException
    families={ipaddress.ip_address(x).version for x in http["addresses"]}
    hosts=(["127.0.0.1"] if 4 in families else [])+(["::1"] if 6 in families else [])
    tls=http["tls"];cert=verify_certificate(tls) if tls is not None else None
    # systemctl reload acknowledges signalling, not completion of the
    # graceful Nginx worker switch. Allow a bounded convergence window.
    deadline=time.monotonic()+15
    for secure in ((False,True) if tls is not None else (False,)):
        for host in hosts:
            for domain in http["domains"]:
                last_status=None;last_retry=False;last_identity=False
                while True:
                    try:
                        with socket.create_connection((host,443 if secure else 80),timeout=3) as raw:
                            connection=ssl.create_default_context().wrap_socket(raw,server_hostname=domain) if secure else raw
                            try:
                                if secure:require(hashlib.sha256(connection.getpeercert(binary_form=True)).digest()==cert,"TLS de manutenção diverge")
                                connection.sendall(("HEAD /.__cdns_maintenance_probe HTTP/1.1\r\nHost: "+domain+"\r\nConnection: close\r\n\r\n").encode("ascii"))
                                response=HTTPResponse(connection,method="HEAD");response.begin()
                                last_status=response.status;last_retry=response.getheader("Retry-After")=="60"
                                last_identity=response.getheader("X-CDNS-Maintenance")==http["slug"]
                                if last_status==503 and last_retry and last_identity:break
                            finally:
                                if secure:connection.close()
                    except (OSError,HTTPException):pass
                    require(time.monotonic()<deadline,
                            "manutenção não convergiu: status="+str(last_status)+" retry="+str(last_retry)+" identidade="+str(last_identity))
                    time.sleep(.25)
    return True

class ActiveRuntime(Runtime):
    def __init__(self,slug,fingerprint,admitted,job,pair,proof):
        super().__init__(slug,fingerprint,admitted,job,pair,dedicated=True)
        self.native=proof;self.pause_adapter=None;self.paused=False
    def preflight(self):
        value,self.source,self.http,self.ring,self.policy,self.mount_identity=material(self.slug,self.fingerprint,self.admitted,self.pair,self.native)
        self.expected=plan(value);account=pwd.getpwnam("vps-site-"+self.slug)
        require(account.pw_uid==value["site"]["uid"],"UID de site mudou")
        self.site_ids=(account.pw_uid,account.pw_gid)
        require(self.active_proof(),"runtime ativo não comprovado")
        self.pause_adapter=Maintenance(self.http,self.http["maintenance"],self.folder/"http",boundary=lambda:native_proof(self.native),
            syntax=syntax,reload_services=reload_services,wait_idle=self.wait_idle,prove_active=self.active_if_exact,
            prove_paused=lambda:maintenance_health(self.http))
        return value
    def wait_idle(self):
        from site_removal import wait_idle
        wait_idle(self.site_ids[0],timeout=20)
        require_only_uid_process(self.site_ids[0]);return True
    def active_proof(self):
        current,http=source_material(self.slug,self.fingerprint,native_locks_proven=lambda:native_proof(self.native))
        require(digest(current)==self.expected["source"] and http==self.http
                and digest(service_proof())==self.expected["services"],"runtime ativo divergente")
        return published_runtime_health(self.slug,http)
    def active_if_exact(self):
        try:return self.active_proof() is True
        except (OSError,RuntimeError,ValueError,__import__("subprocess").SubprocessError):return False
    def confinement(self,children):
        require(native_proof(self.native) and plan_policy(check_children(children,unit=ACTIVE_UNIT),ACTIVE_UNIT)==self.policy
                and stage_identity(empty=False)==self.mount_identity,"isolamento backup ativo mudou")
        return True
    def boundary(self,expected,worker=None):
        require(self.expected==expected and stage_identity(empty=False)==self.mount_identity,"plano ou mount ativo mudou")
        if not self.paused:
            require(worker is None,"processo de captura fora da pausa")
            return self.active_proof()
        current,http=source_material(self.slug,self.fingerprint,native_locks_proven=lambda:native_proof(self.native),
                    disabled_backup=self.folder/"http",worker=worker)
        return digest(current)==expected["source"] and http==self.http and digest(service_proof())==expected["services"]
    def quiesce(self,expected):
        require(self.boundary(expected),"runtime mudou antes da pausa")
        require(self.pause_adapter.pause(),"pausa recusada")
        self.paused=True
        return self.boundary(expected)
    def quiescent(self,expected):
        return self.paused and self.boundary(expected)
    def capture_encrypt(self,expected,job):
        require(job==self.job and self.pair==compatible_pair(MINIMUM) and self.quiescent(expected) and self.confinement({}),"pausa de captura não comprovada")
        self.stage.parent.mkdir(mode=0o711);self.stage.parent.chmod(0o711)
        self.parent_id=exact_folder(self.stage.parent,0o711)
        self.stage.mkdir(mode=0o700);os.chown(self.stage,*self.site_ids)
        self.stage_id=exact_folder(self.stage,0o700,self.site_ids[0])
        fd=os.open(self.candidate,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        try:
            self.cipher_id=file_identity(self.candidate)
            require(self.cipher_id==(os.fstat(fd).st_dev,os.fstat(fd).st_ino),"candidato ativo mudou")
            journal(self.folder/"assets.json",{"stage":self.stage_id,"parent":self.parent_id,"cipher":self.cipher_id},initial=True)
            return capture(expected["site"],job,self.admitted,site_ids=self.site_ids,ring=self.ring,keyid=expected["key_id"],
                           boundary=lambda worker:self.boundary(expected,worker),cipher_fd=fd,app=APP,
                           guard=self.confinement,deadline=time.monotonic()+120,extended_sqlite=extended_sqlite_supported(self.pair))
        finally:os.close(fd)
    def retire_plaintext(self,expected,job):
        # A failed maintenance transition may have changed the publication
        # before capture started. No plaintext was allocated in this case;
        # the exact old runtime must still be resumed once by the transaction.
        require(expected==self.expected and job==self.job,"identidade de limpeza ativa divergente")
        if self.parent_id is None and self.stage_id is None and not os.path.lexists(self.stage.parent):
            return self.confinement({})
        return super().retire_plaintext(expected,job)
    def resume(self,expected):
        require(self.expected==expected and self.pause_adapter is not None,"retomada ativa sem prova")
        require(self.pause_adapter.resume(),"retomada ativa recusada")
        self.paused=False
        return self.active_proof()
    def services_restored(self,expected):
        return not self.paused and self.boundary(expected)

def maintenance_window():
    from site_sftp_qa_smoke import qa_update_window
    auto=Path("/var/lib/vps-control-qa-updater/auto.json")
    qa_update_window(auto)
    require(json.loads(auto.read_text())["next_check"]>=int(time.time())+360,"aguarde janela de manutenção antes do backup ativo")
    return True

def run(params,job,proof):
    require(type(job) is str and JOB.fullmatch(job) and native_proof(proof),"pedido de backup ativo inválido")
    slug=params["slug"];fp=params["fingerprint"];size=params["admitted_bytes"]
    if params["action"]=="backup-active-plan":
        def action(pair):
            check_history(job.replace("-",""));state,*_=material(slug,fp,size,pair,proof)
            return {"site":slug,"admitted_bytes":size,"approval":digest(plan(state))}
        return locked(job,action)
    require(params["action"]=="backup-active-apply" and params["snapshot"] is True and params["downtime"] is True,
            "confirmação explícita de pausa e snapshot obrigatória")
    require(maintenance_window(),"janela de manutenção indisponível")
    return locked(job,lambda pair:backup(ActiveRuntime(slug,fp,size,job.replace("-",""),pair,proof),
        job.replace("-",""),params["approval"],confirmed=True),mutating=True)
