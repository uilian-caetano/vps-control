"""Root lease adapter with native FLOCKs; no CLI or activation entry point."""
import os,fcntl,json,hashlib,subprocess,time,stat,grp
from pathlib import Path
from contextlib import contextmanager
from site_hosting_transaction import directory,create,journal,sync_directory
from site_sftp_alias_lock_proof import LOCKS,file_ids,lock_rows
from site_sftp_alias_coordinator import committed
from site_sftp_alias_runtime import material as startup_material,release_identity
from site_sftp_alias_assets import read_names
from site_sftp_mixed_inventory import site_for
from site_sftp_external_plan import proposal,timed_fixture_batch
from site_sftp_external_projection import projected_config
from site_sftp_external_transaction import material,digest,require
from site_sftp_external_lease import marker
from site_sftp_external_marker_io import ROOT as LEASE,NAME,read,boot_digest,now_ns,unique
from site_sftp_external_guard_probe import LIVE_TABLE,prove as prove_guard
from site_sftp_external_boundary import protection
from site_sftp_external_receipt import verify as verify_external,check_listeners
from site_sftp_alias_receipt import verify as verify_local
from site_firewall_inventory import parse
from site_sftp_store import read_bytes
import site_sftp_systemd as system
CONTROL=Path("/run/vps-control-sftp-external-control")
LAST=Path("/run/vps-control-sftp-external-last.json")
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}

def run(*args,body=None):
    return subprocess.run(args,input=body,check=True,timeout=20,capture_output=True,text=True,env=ENV).stdout

@contextmanager
def locks():
    require(os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","root/systemd obrigatório")
    wanted=file_ids();fds=[]
    try:
        for i,p in enumerate(LOCKS):
            fd=os.open(p,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK);fds.append(fd)
            st=os.fstat(fd);require((st.st_dev,st.st_ino)==wanted[i],"inode da trava mudou")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        lock_rows(Path("/proc/locks").read_text(),os.getpid(),wanted)
        yield wanted
        lock_rows(Path("/proc/locks").read_text(),os.getpid(),wanted)
    finally:
        for fd in reversed(fds):os.close(fd)

def table_absent():
    raw=run("/usr/sbin/nft","-j","-n","list","tables")
    rows=parse(raw)
    require(all(set(r)=={"table"} for r in rows),"inventário nft inconclusivo")
    return not any(r["table"].get("family")=="inet" and r["table"].get("name")==LIVE_TABLE for r in rows)

def proved_guard(plan,active):
    return prove_guard(run("/usr/sbin/nft","-j","-n","list","table","inet",LIVE_TABLE),
                       plan["endpoint"],timeout=plan["seconds"],active=active,table_name=LIVE_TABLE)

def window(seconds):
    from github_qa_auto import validate
    from github_qa_deploy import pending_jobs,QUEUE
    from site_backup_active_request import require_clear
    from hosting_runtime import available_memory
    require_clear(include_external=False)
    require(not pending_jobs(include_external=False) and not any(QUEUE.glob("*.qa-request")),"há operações pendentes")
    require(available_memory()>=384*1024,"margem de memória SFTP insuficiente")
    base=Path("/var/lib/vps-control-qa-updater");directory(base)
    path=base/"auto.json";st=path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_gid in {0,grp.getgrnam("vps-control-agent").gr_gid}
            and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o640 and 0<st.st_size<=4096
            and not os.path.lexists(base/"auto-running"),"estado do atualizador divergente")
    value=validate(json.loads(read_bytes(path,0o640,4096),object_pairs_hook=unique))
    require(value["enabled"] is True and value["status"]=="waiting"
            and value["next_check"]-int(time.time())>=seconds+150,"janela de manutenção insuficiente")
    return True

def candidate(endpoint,grants,seconds):
    selected=committed();require(selected is not None and selected["isolated"] and selected["records"],"geração ausente")
    files,proof=startup_material();require(proof==selected,"geração mudou")
    names=read_names(selected["names"],selected["records"])
    ext=projected_config([(site_for(r),r["method"]) for r in selected["records"]],names,endpoint,grants)
    protected,host=protection(endpoint,selected)
    plan=material(endpoint,ext["approval"],generation=digest(selected),release=release_identity(),protected=protected,boot=boot_digest(),seconds=seconds)
    return plan,selected,ext,host

def stable_local(selected):
    require(committed()==selected,"geração mudou")
    system.verify_runtime(selected["records"],alias=True)
    require(verify_local(selected) is True,"recibo local inválido")
    return True

class Runtime:
    def __init__(self,endpoint,grants,seconds,job,lock_ids,*,preflight_window=window):
        self.endpoint=endpoint;self.grants=grants;self.seconds=seconds;self.job=job;self.lock_ids=lock_ids
        self.g=None;self.envelope=None;self.plan=None;self.selected=None;self.ext=None;self.host=None
        self.preflight_window=preflight_window
    def locked(self):
        require(file_ids()==self.lock_ids,"trava mudou")
        return lock_rows(Path("/proc/locks").read_text(),os.getpid(),self.lock_ids)
    def preflight(self):
        self.locked();require(self.preflight_window(self.seconds) is True,"janela não comprovada");plan,selected,ext,host=candidate(self.endpoint,self.grants,self.seconds)
        require(not os.path.lexists(LEASE),"lease anterior existe")
        system.assert_idle(alias=True);stable_local(selected)
        if self.plan is None:self.plan,self.selected,self.ext,self.host=plan,selected,ext,host
        else:require((plan,selected,ext,host)==(self.plan,self.selected,self.ext,self.host),"baseline mudou")
        return plan
    def local_clear(self,m):
        self.locked();return stable_local(self.selected)
    def lease_absent(self,m):return not os.path.lexists(LEASE)
    def guard_absent(self,m):self.locked();return table_absent()
    def record(self,row,initial):
        self.locked();require(row["job"]==self.job and row["plan"]==self.plan,"journal divergente")
        if initial:
            require(not os.path.lexists(CONTROL),"controle anterior existe")
            CONTROL.mkdir(mode=0o700)
        directory(CONTROL,private=True)
        journal(CONTROL/"transaction.json",{"row":row,"grants":self.grants,"host":self.host},initial=initial)
    def install_guard(self,m):
        self.locked();require(self.guard_absent(m),"guard preexistente")
        body=timed_fixture_batch(m["endpoint"],m["seconds"],table_name=LIVE_TABLE)
        run("/usr/sbin/nft","-c","-f","-",body=body)
        require(self.guard_absent(m),"guard surgiu")
        run("/usr/sbin/nft","-f","-",body=body)
        self.g=proved_guard(m,True)
        return self.g
    def prove_guard(self,m,g,active):
        self.locked();return proved_guard(m,active)==g and g==self.g
    def exact_owned_guard(self,m):
        self.locked()
        if self.g is None:return None
        for active in (True,False):
            try:
                if proved_guard(m,active)==self.g:return self.g
            except (RuntimeError,ValueError,subprocess.SubprocessError):pass
        return None
    def write_lease(self,m,g):
        self.locked();require(self.prove_guard(m,g,True) and self.lease_absent(m),"guard/lease inesperado")
        LEASE.mkdir(mode=0o700)
        self.envelope={"marker":marker(m,g,self.job,now_ns()),"grants":self.grants}
        create(LEASE/NAME,(json.dumps(self.envelope,sort_keys=True)+"\n").encode("ascii"),0o600)
        sync_directory(LEASE)
        return read()==self.envelope
    def context(self):
        row=self.envelope
        return {"marker":row,"guard":self.g,"proof":{"listen":self.plan["endpoint"]["listen"],"allow_users":self.ext["allow_users"],
                "lease":digest(row["marker"]),"config_sha256":hashlib.sha256(self.ext["config"].encode("ascii")).hexdigest()}}
    def start_external(self,m,g):
        self.locked();require(self.prove_guard(m,g,True),"guard não ativo")
        system.assert_idle(alias=True);stable_local(self.selected)
        system.ctl("stop",system.SERVICE);system.require_stopped()
        system.ctl("start",system.SERVICE)
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            try:
                if self.prove_external(m,g):return True
            except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):time.sleep(.15)
        return False
    def prove_external(self,m,g):
        self.locked();return verify_external(self.selected,self.context())["pid"]>1
    def protected(self,m):
        self.locked();return protection(m["endpoint"],self.selected)==(m["protected"],self.host) and committed()==self.selected and release_identity()==m["release"]
    def fence(self,m,g):
        self.locked();require(self.exact_owned_guard(m)==g,"guard desconhecido")
        run("/usr/sbin/nft","flush","set","inet",LIVE_TABLE,"clients4")
        return self.prove_guard(m,g,False)
    def clear_lease(self,m,g):
        self.locked();require(self.prove_guard(m,g,False),"guard não fechado")
        # Before removing source marker, stop only the exact managed daemon.
        require(system.property_value("FragmentPath")=="/etc/systemd/system/"+system.SERVICE
                and not system.property_value("DropInPaths"),"unidade SFTP desconhecida")
        if system.listeners().strip():
            pid=int(system.property_value("MainPID"))
            try:check_listeners(system.listeners(),pid,m["endpoint"]["listen"])
            except ValueError:system.verify_listener(system.listeners(),pid)
        system.ctl("stop",system.SERVICE);system.require_stopped()
        if os.path.lexists(LEASE):
            require(read()==self.envelope,"marcador externo desconhecido")
            (LEASE/NAME).unlink();LEASE.rmdir()
        return self.lease_absent(m)
    def recover_local(self,m,g):
        self.locked();require(self.prove_guard(m,g,False) and self.lease_absent(m),"barreira ou marcador não comprovado")
        system.start_service(self.selected["records"],alias=True)
        return stable_local(self.selected)
    def remove_guard(self,m,g):
        self.locked();require(self.prove_guard(m,g,False) and self.lease_absent(m) and self.local_clear(m),"retorno local não comprovado")
        run("/usr/sbin/nft","-f","-",body="delete table inet handle "+str(g["table"])+"\n")
        return self.guard_absent(m)

    def finish(self):
        self.locked()
        path=CONTROL/"transaction.json"
        value=json.loads(read_bytes(path,0o600,65536),object_pairs_hook=unique)
        row=value["row"]
        require(row["job"]==self.job and row["plan"]==self.plan and row["phase"] in ("closed","rolled_back")
                and self.guard_absent(self.plan) and self.lease_absent(self.plan) and self.local_clear(self.plan),
                "fechamento não comprovado")
        directory(CONTROL,private=True)
        require({p.name for p in CONTROL.iterdir()}=={"transaction.json"},"controle externo inesperado")
        if os.path.lexists(LAST):
            previous=json.loads(read_bytes(LAST,0o600,65536),object_pairs_hook=unique)
            require(type(previous) is dict and set(previous)=={"row","grants","host"}
                    and previous["row"].get("phase") in ("closed","rolled_back"),"recibo anterior exige revisão")
        journal(LAST,value,initial=not os.path.lexists(LAST))
        path.unlink();CONTROL.rmdir();sync_directory(CONTROL.parent)
        return True
