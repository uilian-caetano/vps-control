"""Exact maintenance-only virtual host for a managed active PHP backup.
Preserves each HTTP/HTTPS listener and certificate. No PHP/static execution,
DNS or certificate mutation. Only the already verified selected config and
pool are altered, with private byte-exact originals and recovery journal.
"""
import ipaddress,os,tempfile
from pathlib import Path
from site_specs import domain_name
from site_hosting_transaction import require,check_file,check_link,create,digest,directory,journal,sync_directory
from site_hosting_tls_transaction import read_record,check_private_backup

def render(slug,names,ips,tls):
    require(type(slug) is str and type(names) in (list,tuple) and 0<len(names)<=10
            and type(ips) is set and 0<len(ips)<=4 and type(tls) is bool,"modelo de manutenção inválido")
    from site_specs import SiteSpec
    SiteSpec(slug,"backup.example.net")
    domains=[domain_name(n) for n in names];require(len(set(domains))==len(domains),"nomes de manutenção duplicados")
    families={ipaddress.ip_address(ip).version for ip in ips}
    result=[]
    for secure in ((False,True) if tls else (False,)):
        for name in domains:
            port=443 if secure else 80;ssl=" ssl" if secure else ""
            rows=["server {"]
            if 4 in families:rows.append(f"    listen {port}{ssl};")
            if 6 in families:rows.append(f"    listen [::]:{port}{ssl};")
            if secure:
                lineage="/etc/letsencrypt/live/vps-control-"+slug
                rows.extend([f"    ssl_certificate {lineage}/fullchain.pem;",f"    ssl_certificate_key {lineage}/privkey.pem;",
                             "    ssl_protocols TLSv1.2 TLSv1.3;"])
            rows.extend([f"    server_name {name};","    server_tokens off;","    add_header Retry-After 60 always;",f"    add_header X-CDNS-Maintenance {slug} always;",
                         "    default_type text/plain;","    return 503 'Manutencao temporaria';","}"])
            result.append("\n".join(rows)+"\n")
    return "\n".join(result).encode("ascii")

def record_for(plan,body,status):
    return {"slug":plan["slug"],"status":status,"files":{str(path):digest(data) for path,data in plan["files"].items()},
            "link":str(plan["link"]),"maintenance":digest(body)}

def verify_saved(plan,body,folder):
    directory(folder,private=True)
    row=read_record(folder/"deactivation.json")
    require(row==record_for(plan,body,row.get("status")) and row["status"] in
            ("preparing","disabled","rolled_back","review"),"diário de manutenção divergente")
    for path,data in plan["files"].items():check_private_backup(folder/("nginx.conf" if path==plan["nginx"] else "fpm.conf"),data)
    check_private_backup(folder/"maintenance.conf",body)
    return row

def replace_exact(path,old,new):
    check_file(path,old);fd,temp=tempfile.mkstemp(prefix=".vps-maint-",dir=path.parent)
    try:
        os.fchmod(fd,0o644)
        with os.fdopen(fd,"wb",closefd=False) as out:out.write(new);out.flush();os.fsync(fd)
        check_file(path,old);os.replace(temp,path);sync_directory(path.parent);check_file(path,new)
    finally:
        os.close(fd)
        if os.path.lexists(temp):Path(temp).unlink()

def prove_current(plan,body,folder,*,paused):
    row=verify_saved(plan,body,folder);nginx=plan["nginx"];link=plan["link"]
    check_link(link,nginx)
    if paused:
        require(row["status"]=="disabled","manutenção não comprovada")
        check_file(nginx,body)
        for path in plan["files"]:
            if path!=nginx:require(not os.path.lexists(path),"pool voltou durante manutenção")
    else:
        # In recovery, only exact original or exact maintenance is permitted.
        try:check_file(nginx,body)
        except (OSError,RuntimeError,ValueError):check_file(nginx,plan["files"][nginx])
        for path,data in plan["files"].items():
            if path!=nginx and os.path.lexists(path):check_file(path,data)
    return True

class Maintenance:
    def __init__(self,plan,body,folder,*,boundary,syntax,reload_services,wait_idle,prove_active,prove_paused=lambda:True):
        self.plan=plan;self.body=body;self.folder=Path(folder);self.boundary=boundary
        self.syntax=syntax;self.reload=reload_services;self.wait_idle=wait_idle
        self.active=prove_active;self.paused_probe=prove_paused
        self.started=False;self.resume_started=False
    def pause(self):
        require(not self.started and self.boundary() is True and self.active() is True and not os.path.lexists(self.folder),
                "manutenção recusada")
        self.started=True;self.folder.mkdir(mode=0o700)
        nginx=self.plan["nginx"];link=self.plan["link"]
        for path,data in self.plan["files"].items():
            check_file(path,data);create(self.folder/("nginx.conf" if path==nginx else "fpm.conf"),data,0o600)
        create(self.folder/"maintenance.conf",self.body,0o600);check_link(link,nginx)
        journal(self.folder/"deactivation.json",record_for(self.plan,self.body,"preparing"),initial=True)
        try:
            replace_exact(nginx,self.plan["files"][nginx],self.body)
            for path,data in self.plan["files"].items():
                if path!=nginx:check_file(path,data);path.unlink();sync_directory(path.parent)
            self.syntax();self.reload()
            require(self.wait_idle() is True and self.paused_probe() is True,"manutenção não comprovada")
            journal(self.folder/"deactivation.json",record_for(self.plan,self.body,"disabled"))
            return prove_current(self.plan,self.body,self.folder,paused=True)
        except BaseException:
            journal(self.folder/"deactivation.json",record_for(self.plan,self.body,"review"));raise
    def resume(self):
        require(not self.resume_started,"retomada de manutenção não pode repetir");self.resume_started=True
        if not self.started or not os.path.lexists(self.folder):return self.active()
        return recover(self.plan,self.body,self.folder,boundary=self.boundary,syntax=self.syntax,reload_services=self.reload,prove_active=self.active)

def recover(plan,body,folder,*,boundary,syntax,reload_services,prove_active,parent_recovery=False):
    folder=Path(folder);require(boundary() is True and prove_current(plan,body,folder,paused=False),"manutenção divergente")
    require(type(parent_recovery) is bool,"tipo de recuperação inválido")
    marker=folder/("recovery-parent.json" if parent_recovery else "recovery.json")
    prior=folder/"recovery.json"
    if parent_recovery and os.path.lexists(prior):
        value=read_record(prior)
        require(value==record_for(plan,body,value.get("status")) and value["status"] in ("recovering","review","done"),
                "retomada anterior divergente")
    if os.path.lexists(marker):
        require(read_record(marker)==record_for(plan,body,"done") and prove_active() is True,"recuperação anterior exige revisão")
        return True
    journal(marker,record_for(plan,body,"recovering"),initial=True)
    try:
        nginx=plan["nginx"]
        if prove_active() is not True:
            # An exact maintenance config is the only permitted overwritten
            # path. Restore missing exact pool; never replace unknown contents.
            for path,data in plan["files"].items():
                if path==nginx:continue
                if os.path.lexists(path):check_file(path,data)
                else:create(path,data,0o644);sync_directory(path.parent)
            try:check_file(nginx,body)
            except (OSError,RuntimeError,ValueError):check_file(nginx,plan["files"][nginx])
            else:replace_exact(nginx,body,plan["files"][nginx])
            check_link(plan["link"],nginx);syntax();reload_services()
        require(boundary() is True and prove_active() is True,"retomada não comprovada")
        journal(marker,record_for(plan,body,"done"));return True
    except BaseException:
        journal(marker,record_for(plan,body,"review"));raise
