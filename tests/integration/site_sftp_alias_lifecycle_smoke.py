"""Actual root wrapper and restricted worker transaction in disposable Debian.

No production data. This runs after the synthetic first-grant recovery fixture;
the exact managed unit, DB, accounts, file manifests, flock ownership, release
digest, generation receipt, namespace, PAM and SFTP protocol are real.
"""
import fcntl,json,os,pwd,secrets,stat,subprocess,sys,time
from pathlib import Path
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_identity import STATE,live_identity
from site_sftp_mixed_inventory import entry,change
from site_sftp_mixed_store import read_registry
from site_sftp_password_store import read as read_passwords
from site_sftp_alias_coordinator import coordinator,Runtime,committed
from site_sftp_alias_runtime import release_identity
from site_sftp_alias_lock_proof import identity,prove,normalize_maintenance
from site_sftp_alias_assets import read_names
from site_sftp_plan import HOSTKEY,public_key
from site_sftp_password_pam import admin_snapshot
from site_sftp_mixed_lifecycle import verify_identities,CONFIG
from site_sftp_qa_smoke import create_fixture
from site_hosting_transaction import require,create
from site_sftp_systemd import require_stopped,assert_idle
from provision_site_account import state_lock,install
from activate_hosting_site import LOCK
from release_compatibility import MANIFEST
from bind_site_inventory import DATABASE
from panel_release import tree
import site_sftp_systemd as system

A=SiteSpec("aliasfirst","aliasfirst.test",local=True)
B=SiteSpec("aliassecond","aliassecond.test",local=True)
ROOT=Path("/opt/cdns-sftp-lifecycle-fixture")
UNIT="/system.slice/vps-control-sftp-worker.service"
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8","HOME":"/nonexistent"}

def boundary(worker=False):
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0
            and Path("/.dockerenv").is_file() and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"somente container descartável")
    if worker:require(Path("/proc/self/cgroup").read_text().strip()=="0::"+UNIT,"worker sintético divergente")

def run(*args,stdin=None,env=None,success=True,timeout=25):
    p=subprocess.run(args,input=stdin,capture_output=True,text=True,timeout=timeout,env=ENV if env is None else env)
    if success is not None:require((p.returncode==0)==success,"comando SFTP sintético recusado: "+Path(args[0]).name+" "+str(p.returncode))
    return p.stdout

def setup():
    boundary();require(not os.path.lexists(ROOT) and not DATABASE.exists() and not MANIFEST.exists()
                       and read_registry(STATE)==[] and require_stopped(),"fixture ocupada")
    try:pwd.getpwnam("vps-control-panel")
    except KeyError:run("/usr/sbin/useradd","--system","--user-group","--no-create-home","--shell","/usr/sbin/nologin","vps-control-panel")
    # Existing directories belong only to other synthetic fixtures in this
    # exact network-none container. Match the real account provisioning.
    for path,mode in ((Path("/srv/vps-control"),0o755),(Path("/srv/vps-control/sites"),0o711)):
        require(path.is_dir() and path.stat().st_uid==0 and path.stat().st_gid==0,"diretório sintético divergente")
        path.chmod(mode)
    account=state_lock()
    try:
        for site in (A,B):install(site)
    finally:os.close(account)
    DATABASE.parent.mkdir(mode=0o700,exist_ok=True);create_fixture(DATABASE,[A,B])
    ROOT.mkdir(mode=0o700)
    run("/usr/bin/ssh-keygen","-q","-t","ed25519","-N","","-f",str(ROOT/"key"))
    for name in ("secret","new-secret"):
        secret=secrets.token_urlsafe(24)
        create(ROOT/name,secret.encode(),0o600)
        hashed=run("/usr/bin/php8.4","-r",'echo password_hash(stream_get_contents(STDIN),PASSWORD_BCRYPT,["cost"=>12]);',stdin=secret)
        create(ROOT/(name+".hash"),hashed.encode(),0o600)
    create(ROOT/"askpass",b'#!/bin/sh\nprintf "%s\\n" "$VPS_TEST_PASSWORD"\n',0o700)
    create(ROOT/"upload",b"synthetic upload",0o600)
    MANIFEST.parent.mkdir(mode=0o700,exist_ok=True)
    create(MANIFEST,(json.dumps({"app":tree(APP),"units":{}},sort_keys=True)+"\n").encode(),0o600)
    require(len(release_identity())==64,"release sintética não comprovada")

def idle():
    deadline=time.monotonic()+10
    while True:
        try:assert_idle(alias=True);return
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
            require(time.monotonic()<deadline,"sessão sintética ainda ativa")
            time.sleep(.15)

def client(login,commands,*,password=None,success=True):
    opts=["-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(ROOT/"known"),
          "-o","GlobalKnownHostsFile=/dev/null","-o","ConnectTimeout=5","-o","ConnectionAttempts=1",
          "-o","IdentitiesOnly=yes"]
    env=dict(ENV)
    if password is None:
        opts+=["-o","BatchMode=yes","-o","PreferredAuthentications=publickey","-i",str(ROOT/"key"),"-b","-"]
    else:
        opts+=["-o","BatchMode=no","-o","PreferredAuthentications=password","-o","PubkeyAuthentication=no",
               "-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1"]
        env.update(SSH_ASKPASS=str(ROOT/"askpass"),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",VPS_TEST_PASSWORD=password)
    return run("/usr/bin/sftp","-q","-P","2222",*opts,login+"@127.0.0.1",stdin=commands,env=env,success=success)

def exercise():
    boundary(worker=True)
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);account=None
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        original=os.fstat(fd);os.fchmod(fd,0o644)
        require(normalize_maintenance(fd) and stat.S_IMODE(LOCK.stat().st_mode)==0o600
                and (LOCK.stat().st_dev,LOCK.stat().st_ino)==(original.st_dev,original.st_ino),
                "normalização da trava legada não comprovada")
        owner=identity(os.getpid());require(prove(owner),"FLOCKs reais não comprovados")
        print("OK native historical 0644 maintenance lock tightened to 0600 under both real FLOCKs; inode unchanged.",flush=True)
        release=release_identity();hosts={r.pw_name for r in pwd.getpwall()}
        _,au,ag=live_identity(A.slug);_,bu,bg=live_identity(B.slug)
        key=public_key((ROOT/"key.pub").read_text().strip()).strip()
        secret=(ROOT/"secret").read_text();h=(ROOT/"secret.hash").read_text()
        new_secret=(ROOT/"new-secret").read_text();new_h=(ROOT/"new-secret.hash").read_text()
        def invoke(new,new_hashes,index,selected=None,runtime=None):
            old=read_registry(STATE);old_hashes=read_passwords(CONFIG,old)
            verify_identities(old,live_identity);verify_identities(new,live_identity)
            return coordinator(STATE,old,new,old_hashes,new_hashes,
                "2caaf000-1111-4444-aaaa-00000000000"+str(index),
                Runtime() if runtime is None else runtime,owner=owner,release=release,
                host_names=hosts,select_short=selected,prove_owner=lambda:prove(owner))
        before=admin_snapshot([A.user,B.user])
        first=[entry(A,au,ag,"key",key)]
        require(invoke(first,{},1,A.slug)=={"status":"done","changed":True},"concessão chave falhou")
        known="[127.0.0.1]:2222 "+public_key(Path(HOSTKEY+".pub").read_text().strip())
        create(ROOT/"known",known.encode(),0o600)
        client("aliasfirst","put "+str(ROOT/"upload")+" /public/one\n")
        idle()
        both=change(first,B,bu,bg,"password",h)
        require(invoke(both,{B.user:h},2,B.slug)=={"status":"done","changed":True},"concessão senha falhou")
        saved=committed();names=read_names(saved["names"],both)
        require(names[A.slug][3]=="aliasfirst" and names[B.slug][3]=="aliassecond","nomes não confirmados")
        client("aliassecond","put "+str(ROOT/"upload")+" /public/two\nquit\n",password=secret)
        client("aliasfirst","get /public/one "+str(ROOT/"download")+"\n")
        require((ROOT/"download").read_bytes()==b"synthetic upload" and (Path(A.root)/"one").stat().st_uid==au
                and (Path(B.root)/"two").stat().st_uid==bu,"isolamento de upload não comprovado")
        client("aliasfirst","get /public/two "+str(ROOT/"foreign")+"\n",success=False)
        require(not (ROOT/"foreign").exists(),"acesso cruzado");idle()
        # The normal restricted worker continues holding its native locks.
        # Separate full-root transient helper is permitted ONLY inside this
        # disposable fixture; no production worker capability is widened.
        helper=subprocess.run(["/usr/bin/systemd-run","--unit=cdns-sftp-external-fixture.service","--wait","--pipe","--collect",
                   "--setenv=VPS_CONTROL_CI_DISPOSABLE=1","/usr/bin/python3","-I","-B",__file__,"external"],capture_output=True,text=True,timeout=90,env=ENV)
        print(helper.stdout,flush=True)
        if helper.returncode:
            print(helper.stderr[-4000:],file=sys.stderr,flush=True)
            raise RuntimeError("fixture externa recusada")
        class FailedAfterStart(Runtime):
            def switch(self,*args):
                super().switch(*args);raise RuntimeError("falha sintética depois do listener")
        changed=change(both,B,bu,bg,"password",new_h)
        try:invoke(changed,{B.user:new_h},3,B.slug,FailedAfterStart())
        except RuntimeError as e:require("anterior restaurada" in str(e),"rollback não comprovado")
        else:raise RuntimeError("falha não injetada")
        require(read_registry(STATE)==both and committed()==saved,"rollback da geração divergente")
        client("aliassecond","ls /public\nquit\n",password=secret)
        client("aliassecond","ls /public\nquit\n",password=new_secret,success=False)
        idle()
        require(invoke(first,{},4)=={"status":"done","changed":True},"revogação de senha falhou")
        client("aliasfirst","ls /public\n");idle()
        require(invoke([],{},5)=={"status":"done","changed":True} and require_stopped(),"última revogação falhou")
        require(read_registry(STATE)==[] and committed()["records"]==[] and not (CONFIG/"passwords").exists()
                and (Path(A.root)/"one").exists() and (Path(B.root)/"two").exists()
                and admin_snapshot([A.user,B.user])==before,"arquivos ou SSH administrativo alterados")
        print("OK exact root alias lifecycle, native worker locks, real key/password, receipt, scoped rollback after listener and revocation.",flush=True)
    finally:
        if account is not None:os.close(account)
        os.close(fd)

def external():
    boundary()
    require(Path("/proc/self/cgroup").read_text().strip()=="0::/system.slice/cdns-sftp-external-fixture.service","helper externo não descartável")
    from site_sftp_external_plan import proposal,timed_fixture_batch
    from site_sftp_external_guard_probe import prove as prove_guard,LIVE_TABLE
    from site_sftp_external_marker_io import ROOT as LEASE,NAME,boot_digest,now_ns,verify_envelope
    from site_sftp_external_boundary import protection,stable_host
    from site_sftp_external_projection import projected_config
    from site_sftp_external_transaction import material,digest
    from site_sftp_external_lease import marker
    from site_sftp_external_receipt import verify as verify_external
    import hashlib
    from site_sftp_mixed_inventory import site_for
    require(not os.path.lexists(LEASE) and LIVE_TABLE not in run("/usr/sbin/nft","-j","-n","list","tables"),"fixture externa ocupada")
    saved=committed();records=read_registry(STATE);require(saved["records"]==records and len(records)==2,"geração fixture divergente")
    system.assert_idle(alias=True)
    server="192.0.2.10";source="192.0.2.11";denied="192.0.2.12";dev="cdnsqaext";peer="cdnsqacli";ns="cdnsqaclient"
    ip="/usr/sbin/ip";nft="/usr/sbin/nft";ctl="/usr/bin/systemctl"
    plan=proposal(enabled=True,address=server,observed_addresses=[server],clients=[source])
    g=None;network=False;namespace=False;lease=False;started=False
    old_known=(ROOT/"known").read_bytes()
    admin_active=run(ctl,"is-active","ssh.service",success=None).strip()=="active"
    try:
        if not admin_active:run(ctl,"start","ssh.service")
        run(ip,"netns","add",ns);namespace=True
        run(ip,"link","add",dev,"type","veth","peer","name",peer);network=True
        run(ip,"link","set",peer,"netns",ns)
        run(ip,"address","add",server+"/24","dev",dev);run(ip,"link","set",dev,"up")
        run(ip,"-n",ns,"link","set","lo","up");run(ip,"-n",ns,"link","set",peer,"up")
        for addr in (source,denied):run(ip,"-n",ns,"address","add",addr+"/24","dev",peer)
        protected,host=protection(plan,saved)
        names=read_names(saved["names"],records)
        grants={B.slug:[source]}
        projected=projected_config([(site_for(r),r["method"]) for r in records],names,plan,grants)
        m=material(plan,projected["approval"],generation=digest(saved),release=release_identity(),protected=protected,boot=boot_digest(),seconds=120)
        body=timed_fixture_batch(plan,120,table_name=LIVE_TABLE)
        run(nft,"-c","-f","-",stdin=body);run(nft,"-f","-",stdin=body)
        g=prove_guard(run(nft,"-j","-n","list","table","inet",LIVE_TABLE),plan,timeout=120,table_name=LIVE_TABLE)
        LEASE.mkdir(mode=0o700);lease=True
        row={"marker":marker(m,g,"3"*32,now_ns()),"grants":grants}
        create(LEASE/NAME,(json.dumps(row,sort_keys=True)+"\n").encode("ascii"),0o600)
        require(verify_envelope(row,plan=m)==g,"lease real não comprovado")
        run(ctl,"stop",system.SERVICE);require(require_stopped(),"daemon local não parou")
        run(ctl,"start",system.SERVICE);started=True
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            lines=system.listener_lines(system.listeners())
            if {r[3] for r in lines if len(r)==6}==set(plan["listen"]) and len(lines)==2:break
            time.sleep(.1)
        else:raise RuntimeError("listener externo dedicado ausente")
        pid=system.property_value("MainPID")
        require(pid.isdigit() and all("pid="+pid+"," in r[5] for r in lines),"listener não pertence ao daemon")
        proof={"listen":plan["listen"],"allow_users":projected["allow_users"],"lease":digest(row["marker"]),
               "config_sha256":hashlib.sha256(projected["config"].encode("ascii")).hexdigest()}
        require(verify_external(saved,{"marker":row,"guard":g,"proof":proof})["pid"]==int(pid),"recibo externo PID divergente")
        print("OK live external lease receipt bound to exact startup generation, marker, kernel guard and daemon PID.",flush=True)
        try:system.verify_service_identity(alias=True)
        except RuntimeError:pass
        else:raise RuntimeError("verificador somente local aceitou externo")
        (ROOT/"known").write_bytes(old_known+b"\n["+server.encode()+b"]:2222 "+public_key(Path(HOSTKEY+".pub").read_text().strip()).encode()+b"\n")
        def remote(login,bind,secret=None,ok=True):
            opts=["-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(ROOT/"known"),
                  "-o","GlobalKnownHostsFile=/dev/null","-o","ConnectTimeout=3","-o","ConnectionAttempts=1","-o","IdentitiesOnly=yes","-o","BindAddress="+bind]
            env=dict(ENV)
            if secret is None:opts+=["-o","BatchMode=yes","-o","PreferredAuthentications=publickey","-i",str(ROOT/"key"),"-b","-"]
            else:
                opts+=["-o","BatchMode=no","-o","PreferredAuthentications=password","-o","PubkeyAuthentication=no",
                       "-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1"]
                env.update(SSH_ASKPASS=str(ROOT/"askpass"),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",VPS_TEST_PASSWORD=secret)
            return run(ip,"netns","exec",ns,"/usr/bin/sftp","-q","-P","2222",*opts,login+"@"+server,stdin="ls /public\nquit\n",env=env,success=ok)
        secret=(ROOT/"secret").read_text()
        remote("aliassecond",source,secret)
        remote("aliasfirst",source,ok=False)
        remote("aliassecond",denied,secret,ok=False)
        client("aliasfirst","ls /public\nquit\n")
        require(stable_host(plan)==host and read_registry(STATE)==records and committed()==saved,"baseline externo mudou")
        print("OK actual managed alias daemon external lease: allowed password, other site/source rejected, local key and admin SSH unchanged.",flush=True)
    finally:
        if g is not None:
            run(nft,"flush","set","inet",LIVE_TABLE,"clients4")
            require(prove_guard(run(nft,"-j","-n","list","table","inet",LIVE_TABLE),plan,timeout=120,active=False,table_name=LIVE_TABLE)==g,"fence não comprovado")
        if started or lease:
            run(ctl,"stop",system.SERVICE);require(require_stopped(),"listener externo não parou")
        if lease:
            (LEASE/NAME).unlink();LEASE.rmdir()
            run(ctl,"start",system.SERVICE)
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                try:system.verify_service_identity(alias=True);break
                except (RuntimeError,OSError,subprocess.SubprocessError):time.sleep(.1)
            else:raise RuntimeError("retorno local não comprovado")
        if g is not None:
            run(nft,"-f","-",stdin="delete table inet handle "+str(g["table"])+"\n")
        (ROOT/"known").write_bytes(old_known)
        if network:run(ip,"link","delete",dev)
        if namespace:run(ip,"netns","delete",ns)
        if not admin_active:run(ctl,"stop","ssh.service")
    require(system.verify_service_identity(alias=True)>1 and read_registry(STATE)==records and committed()==saved,"retorno local divergente")
    print("OK managed external lease fenced, local listener restored before exact guard deletion.",flush=True)

def cleanup():
    boundary();require(require_stopped() and read_registry(STATE)==[],"fixture ativa")
    DATABASE.unlink();MANIFEST.unlink()

if __name__=="__main__":
    require(len(sys.argv)==2 and sys.argv[1] in {"setup","exercise","cleanup","external"},"ação sintética inválida")
    {"setup":setup,"exercise":exercise,"cleanup":cleanup,"external":external}[sys.argv[1]]()
