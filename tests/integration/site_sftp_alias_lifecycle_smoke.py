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
        # Site UID creates a private application SQLite and log; export root
        # worker receives only framed bytes from a resource-limited UID child.
        source=Path(B.root).parent
        app_code="""import os,sqlite3,pathlib,sys
root=pathlib.Path(sys.argv[1]);os.umask(0o077)
(root/'data').mkdir(mode=0o700,exist_ok=True)
(root/'log').mkdir(mode=0o700,exist_ok=True)
db=sqlite3.connect(root/'data'/'sample.db')
db.execute('create table if not exists sample (text)');db.execute('insert into sample values (?)',('synthetic only',));db.commit()
assert db.execute('PRAGMA journal_mode=WAL').fetchone()==('wal',)
db.execute('PRAGMA wal_autocheckpoint=0')
db.execute('insert into sample values (?)',('cdns committed WAL application row',));db.commit()
(root/'log'/'application.log').write_text('synthetic log\\n')
# Simulate a stopped writer without a clean checkpoint: the committed WAL
# remains, with no extra process or lock kept alive by this fixture.
os._exit(0)
"""
        subprocess.run(["/usr/bin/python3","-I","-B","-c",app_code,str(source)],check=True,timeout=10,
                       user=bu,group=bg,extra_groups=[],env=ENV)
        from site_sftp_private_runtime import refresh,clear,metadata,STAGING
        import hashlib,sqlite3
        db_path=source/"data"/"sample.db";log_path=source/"log"/"application.log"
        wal_path=db_path.with_name(db_path.name+"-wal");marker=b"cdns committed WAL application row"
        require(marker not in db_path.read_bytes() and marker in wal_path.read_bytes(),"commit exclusivamente WAL não comprovado")
        def original_hashes():
            return tuple(hashlib.sha256(p.read_bytes()).hexdigest() for p in (db_path,wal_path))
        source_hash=original_hashes()
        require(refresh(B,bu,bg,"2caaf000-1111-4444-aaaa-000000000021",lambda:prove(owner),cap=1<<20),"exporte privado recusado")
        require(metadata(B,bu,bg)["files"]==2 and not any(STAGING.iterdir()),"recibo de exporte divergente")
        client("aliassecond","get /private/data/sample.db "+str(ROOT/"db-download")+"\nget /private/logs/application.log "+str(ROOT/"log-download")+"\nquit\n",password=secret)
        with sqlite3.connect(ROOT/"db-download") as db:require(db.execute("select text from sample").fetchall()==[("synthetic only",),("cdns committed WAL application row",)],"SQLite/WAL exportado divergente")
        require((ROOT/"log-download").read_text()=="synthetic log\n","log exportado divergente")
        client("aliassecond","get /private/data/sample.db-wal "+str(ROOT/"wal-download")+"\n",password=secret,success=None)
        require(not (ROOT/"wal-download").exists(),"WAL bruto não deve ser exportado")
        print("OK committed WAL-only application row in standalone real SFTP SQLite snapshot; raw WAL unavailable.",flush=True)
        client("aliasfirst","get /private/data/sample.db "+str(ROOT/"private-foreign")+"\n",success=False)
        client("aliassecond","put "+str(ROOT/"upload")+" /private/data/foreign.txt\nrm /private/data/sample.db\nquit\n",password=secret,success=None)
        idle()
        require(not (ROOT/"private-foreign").exists() and metadata(B,bu,bg)["files"]==2
                and original_hashes()==source_hash,"escrita ou acesso cruzado em exporte privado")
        require(refresh(B,bu,bg,"2caaf000-1111-4444-aaaa-000000000022",lambda:prove(owner),cap=1<<20),"refresh privado recusado")
        require(clear(B,bu,bg,"2caaf000-1111-4444-aaaa-000000000023",lambda:prove(owner)) and metadata(B,bu,bg) is None,"retirada privada recusada")
        require(refresh(B,bu,bg,"2caaf000-1111-4444-aaaa-000000000024",lambda:prove(owner),cap=1<<20),"nova projeção privada recusada")
        require(original_hashes()==source_hash and log_path.read_text()=="synthetic log\n","originais privados mudaram")
        print("OK private site SQLite/log export, real SFTP download, write/cross-site denied, refresh and clear preserve originals.",flush=True)
        # The normal restricted worker continues holding its native locks.
        # Separate full-root transient helper is permitted ONLY inside this
        # disposable fixture; no production worker capability is widened.
        fcntl.flock(fd,fcntl.LOCK_UN);os.close(account);account=None
        try:
            helper=subprocess.run(["/usr/bin/systemd-run","--unit=cdns-sftp-external-fixture.service","--wait","--pipe","--collect",
                       "--setenv=VPS_CONTROL_CI_DISPOSABLE=1","/usr/bin/python3","-I","-B",__file__,"external"],capture_output=True,text=True,timeout=210,env=ENV)
            print(helper.stdout,flush=True)
            if helper.returncode:
                print(helper.stderr[-4000:],file=sys.stderr,flush=True)
                raise RuntimeError("fixture externa recusada")
        finally:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
            require(prove(owner),"locks originais não retomados")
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
        from site_sftp_plan import ROOT as SFTP_ROOT
        require(not (Path(SFTP_ROOT)/B.user).exists() and db_path.exists() and log_path.exists()
                and original_hashes()==source_hash,
                "revogação privada não preservou originais")
        print("OK private projection removed on SFTP revocation; site SQLite/log originals preserved.",flush=True)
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
    from site_sftp_external_runtime import Runtime,locks,CONTROL,LAST
    from site_sftp_external_transaction import enable,revoke
    from site_sftp_external_receipt import verify as verify_external
    import hashlib
    from site_sftp_mixed_inventory import site_for
    require(not os.path.lexists(LEASE) and LIVE_TABLE not in run("/usr/sbin/nft","-j","-n","list","tables"),"fixture externa ocupada")
    saved=committed();records=read_registry(STATE);require(saved["records"]==records and len(records)==2,"geração fixture divergente")
    system.assert_idle(alias=True)
    server="192.0.2.10";source="192.0.2.11";denied="192.0.2.12";dev="cdnsqaext";peer="cdnsqacli";ns="cdnsqaclient"
    ip="/usr/sbin/ip";nft="/usr/sbin/nft";ctl="/usr/bin/systemctl"
    plan=proposal(enabled=True,address=server,observed_addresses=[server],clients=[source])
    g=None;network=False;namespace=False;runtime=None;lock_context=None;active_row=None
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
        grants={B.slug:[source]}
        # Native maintenance and account locks belong to this actual root
        # coordinator, not the previous restricted worker.
        lock_context=locks();lock_ids=lock_context.__enter__()
        runtime=Runtime(plan,grants,120,"3"*32,lock_ids,preflight_window=lambda seconds: seconds==120)
        m=runtime.preflight()
        result=enable(runtime,"3"*32,digest(m),confirmed=True,snapshot=True,console=True)
        g=runtime.g;row=runtime.envelope
        require(result["status"]=="done" and verify_external(saved,runtime.context())["pid"]>1,"coordenador externo não comprovado")
        active_row={"version":1,"job":"3"*32,"plan":m,"phase":"done","guard":g}
        print("OK actual root coordinator owns both native FLOCKs and verified managed external lease receipt.",flush=True)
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
        require(revoke(runtime,active_row)=={"status":"closed"} and runtime.finish(),"coordenador não retornou local")
        active_row=None
        lock_context.__exit__(None,None,None);lock_context=None
        # Exercise exact installed production CLI with a synthetic updater
        # state; this entire helper runs only in the network-none container.
        cli_trial(server,source,remote,secret,host,saved)
    finally:
        if runtime is not None and active_row is not None:
            require(revoke(runtime,active_row)=={"status":"closed"} and runtime.finish(),"coordenador não retornou local")
            require(not os.path.lexists(CONTROL) and not os.path.lexists(LEASE) and LAST.is_file(),"recibo de fechamento divergente")
        if lock_context is not None:lock_context.__exit__(None,None,None)
        (ROOT/"known").write_bytes(old_known)
        if network:run(ip,"link","delete",dev)
        if namespace:run(ip,"netns","delete",ns)
        if not admin_active:run(ctl,"stop","ssh.service")
    require(system.verify_service_identity(alias=True)>1 and read_registry(STATE)==records and committed()==saved,"retorno local divergente")
    print("OK managed external lease fenced, local listener restored before exact guard deletion.",flush=True)

def cli_trial(server,source,remote,secret,host,saved):
    from site_sftp_external_cli import UNIT,SCRIPT,plan as prepare
    from site_sftp_external_block import busy
    from site_sftp_external_runtime import locks,CONTROL,LEASE,table_absent
    from github_qa_deploy import pending_jobs
    from site_sftp_external_boundary import stable_host
    from site_sftp_external_plan import proposal
    from types import SimpleNamespace
    base=Path("/var/lib/vps-control-qa-updater")
    require(not os.path.lexists(base),"estado QA sintético já ocupado")
    base.mkdir(mode=0o700)
    path=base/"auto.json"
    create(path,json.dumps({"enabled":True,"status":"waiting","next_check":int(time.time())+900,
                            "last_sha":None,"last_build":None}).encode(),0o640)
    command=["/usr/bin/python3","-I","-B",SCRIPT]
    unit_started=False
    try:
        for kill in (True,False):
            args=SimpleNamespace(slug=B.slug,address=server,client=source,seconds=60)
            direct=prepare(args)
            argv=[B.slug,server,source,"60"]
            approved=json.loads(run(*command,"plan",*argv))
            require(direct==approved and approved["login"]=="aliassecond","CLI plano divergente")
            result=json.loads(run(*command,"launch",*argv,approved["approval"],"--confirm","--snapshot","--console"))
            require(result["status"]=="starting","CLI não enfileirou unidade")
            job=result["job"];unit_started=True
            deadline=time.monotonic()+25
            while time.monotonic()<deadline:
                try:
                    state=json.loads(run(*command,"status",job))
                    if state["status"]=="active":break
                except RuntimeError:pass
                time.sleep(.3)
            else:
                print(run("/usr/bin/journalctl","--no-pager","-u",UNIT,"-n","60",success=None),flush=True)
                raise RuntimeError("CLI lease não ativou")
            require(busy() and pending_jobs() and CONTROL.is_dir() and LEASE.is_dir(),"bloqueio concorrente ausente")
            try:
                with locks():raise RuntimeError("locks do lease não retidos")
            except BlockingIOError:pass
            remote("aliassecond",source,secret)
            if kill:run("/usr/bin/systemctl","kill","--kill-whom=main","--signal=SIGKILL",UNIT)
            deadline=time.monotonic()+90
            while time.monotonic()<deadline:
                try:
                    state=json.loads(run(*command,"status",job))
                    if state["status"]=="closed":break
                except RuntimeError:pass
                time.sleep(.5)
            else:
                print(run("/usr/bin/journalctl","--no-pager","-u",UNIT,"-n","60",success=None),flush=True)
                raise RuntimeError("CLI lease não fechou")
            require(not busy() and table_absent() and system.verify_service_identity(alias=True)>1 and committed()==saved,
                    "CLI retorno local não comprovado")
            remote("aliassecond",source,secret,ok=False)
            client("aliasfirst","ls /public\nquit\n")
            require(stable_host(proposal(enabled=True,address=server,observed_addresses=[server],clients=[source]))==host,"SSH administrativo mudou")
            unit_started=False
            print("OK transient lease "+("SIGKILL ExecStopPost recovery" if kill else "automatic deadline closure")+" restored local, blocked concurrent jobs, preserved admin.",flush=True)
    finally:
        if unit_started:
            run("/usr/bin/systemctl","stop",UNIT,success=None)
            print(run("/usr/bin/journalctl","--no-pager","-u",UNIT,"-n","60",success=None),flush=True)
        path.unlink();base.rmdir()


def cleanup():
    boundary();require(require_stopped() and read_registry(STATE)==[],"fixture ativa")
    DATABASE.unlink();MANIFEST.unlink()

def uidproof():
    boundary()
    require(Path("/proc/self/cgroup").read_text().strip()=="0::/system.slice/cdns-sftp-worker-uid-proof.service",
            "unidade de prova UID divergente")
    from site_backup_child import spawn
    _,uid,gid=live_identity(B.slug)
    cap=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(os.getegid()==pwd.getpwnam("vps-control-agent").pw_gid and cap["NoNewPrivs"].strip()=="1"
            and all(int(cap[k],16)==0x200000cf for k in ("CapPrm","CapEff","CapBnd"))
            and all(int(cap[k],16)==0 for k in ("CapInh","CapAmb")),"capacidade do worker divergente")
    code="""import os,sys,json
fields=dict(l.split(':',1) for l in open('/proc/self/status') if ':' in l)
print(json.dumps({'uid':os.geteuid(),'gid':os.getegid(),'groups':os.getgroups(),'nnp':int(fields['NoNewPrivs']),'caps':[int(fields[k],16) for k in ('CapEff','CapPrm','CapInh','CapAmb')]}))
"""
    child=spawn((uid,gid),(),("/usr/bin/python3","-I","-B","-c",code),limit=65536,stdout=subprocess.PIPE)
    data,_=child.communicate(timeout=5)
    require(child.returncode==0 and json.loads(data)=={'uid':uid,'gid':gid,'groups':[],'nnp':1,'caps':[0,0,0,0]},
            "filho UID sob sandbox real divergente")
    print("OK exact hardened SFTP worker default root and bounded capabilities; child site UID/GID, no capabilities or extra groups.",flush=True)


if __name__=="__main__":
    require(len(sys.argv)==2 and sys.argv[1] in {"setup","exercise","cleanup","external","uidproof"},"ação sintética inválida")
    {"setup":setup,"exercise":exercise,"cleanup":cleanup,"external":external,"uidproof":uidproof}[sys.argv[1]]()
