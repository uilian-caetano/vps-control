"""Real OpenSSH alias proof; only inside disposable Debian systemd CI.
No real site, host account, external listener or production entry point.
"""
import grp,os,pwd,re,secrets,shutil,socket,subprocess,sys,tempfile,time
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_plan import ROOT,KEYS,HOSTKEY,public_key
from site_sftp_auth_policy import pam_config,PAM_SERVICE
from site_sftp_login_names import allocate,candidate_config
from site_sftp_password_pam import admin_snapshot,package_proof
from site_sftp_identity_projection import account_current
from site_sftp_alias_assets import assets,names_record
from site_sftp_mixed_inventory import entry,render
from site_sftp_private_namespace import VOLATILE
from site_hosting_transaction import require

PORT=2227
HOST=Path(HOSTKEY)
CONFIG=HOST.parent
CHROOT=Path(ROOT)
POLICY=Path("/etc/pam.d")/PAM_SERVICE
UNIT="cdns-sftp-name-fixture.service"
UNIT_PATH=Path("/etc/systemd/system")/UNIT
PROJECTION=Path("/opt/cdns-sftp-name-fixture")
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8","HOME":"/nonexistent"}

def safe(value,redactions=()):
    for secret in redactions:
        if secret:value=value.replace(secret,"[redacted]")
    return re.sub(r"\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}","[redacted hash]",value)

def run(*args,input=None,env=None,success=True,timeout=25):
    p=subprocess.run(args,input=input,capture_output=True,env=ENV if env is None else env,timeout=timeout)
    if success is not None and (p.returncode==0)!=success:
        # This program runs only in the synthetic network-none fixture.
        # Never echo command arguments, environment, input or password hashes.
        message=safe(p.stderr.decode("utf-8","replace"),((env or {}).get("VPS_TEST_PASSWORD"),))[-1600:]
        raise RuntimeError("comando sintético recusado: "+Path(args[0]).name+" (status "+str(p.returncode)+") "+message)
    return p.stdout.decode("utf-8","replace")

def fixed(path,body,mode=0o600):
    with path.open("x") as f:f.write(body)
    path.chmod(mode)

def controller(action,success=True):
    return run("/usr/bin/systemctl",action,UNIT,success=success,timeout=20)

def startup():
    controller("start")
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        try:
            with socket.create_connection(("127.0.0.1",PORT),timeout=.3):break
        except OSError:time.sleep(.15)
    else:raise RuntimeError("listener sintético ausente")
    require(controller("is-active").strip()=="active","unidade sintética inativa")
    pid=int(run("/usr/bin/systemctl","show",UNIT,"-p","MainPID","--value").strip())
    require(pid>1,"PID sintético inválido")
    return pid

def getent(pid,*args,success=True):
    return run("/usr/bin/nsenter","--mount=/proc/"+str(pid)+"/ns/mnt","/usr/bin/getent",*args,success=success).strip()

def effective(pid,name,site,mode):
    text=run("/usr/bin/nsenter","--mount=/proc/"+str(pid)+"/ns/mnt","/usr/sbin/sshd","-T","-f",str(CONFIG/"sshd_config"),
             "-C","user="+name+",host=localhost,addr=127.0.0.1")
    lines=set(text.splitlines())
    expected={"chrootdirectory "+ROOT+"/"+site.user,"authorizedkeysfile "+KEYS+"/"+site.user,
              "forcecommand internal-sftp -d /public -u 0022 -P symlink,hardlink","disableforwarding yes","permittty no",
              "permitrootlogin no","listenaddress 127.0.0.1:"+str(PORT),
              "authenticationmethods "+("password" if mode=="password" else "publickey"),
              "passwordauthentication "+("yes" if mode=="password" else "no"),
              "pubkeyauthentication "+("no" if mode=="password" else "yes")}
    require(expected<=lines,"política do alias não comprovada: "+str(sorted(expected-lines)))

def configure(sites,entries,names,hashed):
    # Minimal synthetic projection: no other host accounts or groups, no
    # read of /etc/shadow or /etc/gshadow. Account state is checked separately.
    selected=[(site,uid,gid) for site,uid,gid in sites if site.slug in names]
    locked={site.user for site,_,_ in selected if account_current(site.user,run("/usr/bin/passwd","-S",site.user),run("/usr/bin/chage","-l",site.user))}
    passwd=[tuple(row) for row in pwd.getpwall()]
    groups=[(row.gr_name,row.gr_passwd,row.gr_gid,tuple(row.gr_mem)) for row in grp.getgrall()]
    methods={site.slug:method for site,method in entries}
    records=[entry(site,uid,gid,methods[site.slug],hashed[site.user] if methods[site.slug]=="password" else (Path(KEYS)/site.user).read_text().strip())
             for site,uid,gid in selected]
    record=names_record(records,names)
    projected,_=assets(records,hashed,record,passwd,groups,locked,day=int(time.time())//86400,port=PORT)
    disk=render(records,hashed)
    outputs={((VOLATILE if name=="passwords" else PROJECTION)/name):(body.decode("ascii"),mode)
             for name,(body,mode) in projected.items()}
    outputs[CONFIG/"sshd_config"]=(disk["config"],0o600)
    for path in (CONFIG/"passwords",VOLATILE/"passwords"):
        path.unlink(missing_ok=True)
    if "passwords" in disk:outputs[CONFIG/"passwords"]=(disk["passwords"],0o600)
    for file,(body,mode) in outputs.items():
        file.unlink(missing_ok=True);fixed(file,body,mode)


def client(name,known,commands,*,key=None,password=None,askpass=None,success=True,shell=False):
    opts=["-o","ConnectTimeout=5","-o","ConnectionAttempts=1","-o","StrictHostKeyChecking=yes",
          "-o","UserKnownHostsFile="+str(known),"-o","GlobalKnownHostsFile=/dev/null","-o","IdentitiesOnly=yes"]
    env=dict(ENV)
    if key:
        opts+=["-o","BatchMode=yes","-o","PreferredAuthentications=publickey","-i",str(key)]
        if not shell:opts+=["-b","-"]
    else:
        opts+=["-o","BatchMode=no","-o","PreferredAuthentications=password","-o","PubkeyAuthentication=no",
               "-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1"]
        env.update(SSH_ASKPASS=str(askpass),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",VPS_TEST_PASSWORD=password)
    cmd=["/usr/bin/ssh","-T","-p",str(PORT)] if shell else ["/usr/bin/sftp","-v","-P",str(PORT)]
    return run(*cmd,*opts,name+"@127.0.0.1",*(["id"] if shell else []),input=commands.encode(),env=env,success=success)

def smoke():
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0 and Path("/.dockerenv").is_file()
            and Path("/proc/1/comm").read_text().strip()=="systemd" and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},
            "somente fixture systemd sem rede externa")
    require(not any(os.path.lexists(x) for x in (CONFIG,CHROOT,POLICY,UNIT_PATH,PROJECTION,VOLATILE)),"recursos da fixture ocupados")
    package_proof()
    a=SiteSpec("aliasalpha","aliasalpha.test",local=True);b=SiteSpec("aliasbeta","aliasbeta.test",local=True);created=[];redactions=[]
    require(not {a.user,b.user,"aliasalpha","aliasbeta"}&{p.pw_name for p in pwd.getpwall()},"nome sintético já existe")
    try:
        PROJECTION.mkdir(mode=0o700);VOLATILE.mkdir(mode=0o700);CONFIG.mkdir(mode=0o755);CONFIG.chmod(0o755)
        Path(KEYS).mkdir(mode=0o755);Path(KEYS).chmod(0o755)
        CHROOT.mkdir(parents=True,mode=0o755);CHROOT.chmod(0o755)
        Path("/run/sshd").mkdir(mode=0o755,exist_ok=True)
        fixed(POLICY,pam_config(),0o644)
        sites=[]
        for site in (a,b):
            run("/usr/sbin/useradd","--system","--user-group","--no-create-home","--home-dir","/nonexistent","--shell","/usr/sbin/nologin",site.user)
            created.append(site);row=pwd.getpwnam(site.user);sites.append((site,row.pw_uid,row.pw_gid))
            root=CHROOT/site.user;root.mkdir(mode=0o755);root.chmod(0o755)
            public=root/"public";public.mkdir(mode=0o755);os.chown(public,row.pw_uid,row.pw_gid)
        before=admin_snapshot([a.user,b.user])
        host_passwd=Path("/etc/passwd").read_bytes()
        # Only this named daemon sees projected passwd/shadow. NSS uses files
        # for account databases; retain fixture's other settings.
        nss=Path("/etc/nsswitch.conf").read_text().splitlines()
        nss=[line.split(":")[0]+": files" if line.split(":")[0] in ("passwd","group","shadow","gshadow") else line for line in nss]
        fixed(PROJECTION/"nsswitch.conf","\n".join(nss)+"\n",0o644)
        fixed(UNIT_PATH,"[Unit]\nDescription=Disposable SFTP friendly names\n[Service]\nType=simple\nUMask=0077\nRuntimeDirectory=vps-control-sftp\nRuntimeDirectoryMode=0755\n"
              "PrivateMounts=yes\nEnvironment=VPS_CONTROL_CI_DISPOSABLE=1\n"
              "ExecStart=/usr/bin/python3 -I -B /opt/vps-control-panel/installer/debian/site_sftp_private_namespace.py\n",0o644)
        run("/usr/bin/systemctl","daemon-reload")
        with tempfile.TemporaryDirectory(prefix="cdns-short-login-") as directory:
            tmp=Path(directory);key=tmp/"key";known=tmp/"known"
            # /tmp is intentionally mounted noexec in the systemd fixture.
            # Keep that protection and create the fixed client helper only
            # in the root-private, fixture-owned executable /opt directory.
            askpass=PROJECTION/"askpass"
            print("Synthetic /tmp noexec="+str(bool(os.statvfs("/tmp").f_flag & os.ST_NOEXEC))+", fixed /opt client helper.",flush=True)
            require(not os.statvfs(PROJECTION).f_flag & os.ST_NOEXEC,"diretório da fixture não executável")
            for file in (HOST,key):run("/usr/bin/ssh-keygen","-q","-t","ed25519","-N","","-f",str(file))
            fixed(Path(KEYS)/b.user,public_key(key.with_suffix(".pub").read_text().strip()),0o644)
            fixed(known,"[127.0.0.1]:"+str(PORT)+" "+public_key(HOST.with_suffix(".pub").read_text().strip()),0o600)
            fixed(askpass,'#!/bin/sh\nprintf "%s\\n" "$VPS_TEST_PASSWORD"\n',0o700)
            secret=secrets.token_urlsafe(24);redactions.append(secret)
            hashed=run("/usr/bin/php8.4","-r",'echo password_hash(stream_get_contents(STDIN),PASSWORD_BCRYPT,["cost"=>12]);',input=secret.encode());redactions.append(hashed)
            entries=[(a,"password"),(b,"key")]
            names=allocate(sites,{p.pw_name for p in pwd.getpwall()})
            require(names[a.slug][3]=="aliasalpha" and names[b.slug][3]=="aliasbeta","aliases não alocados")
            configure(sites,entries,names,{a.user:hashed})
            pid=startup()
            require((CONFIG/"passwords").read_text()==a.user+":"+hashed+"\n","credencial canônica alterada pelo namespace")
            for site,uid,gid in sites:
                name=names[site.slug][3]
                row=getent(pid,"passwd",name).split(":")
                require(row[0]==name and row[2:4]==[str(uid),str(gid)] and getent(pid,"passwd",str(uid)).split(":")[0]==name,"NSS alias divergente")
                require(not getent(pid,"passwd",site.user,success=False),"nome canônico ainda resolve no daemon")
                groups=run("/usr/bin/nsenter","--mount=/proc/"+str(pid)+"/ns/mnt","/usr/bin/id","-G",name).split()
                require(groups==[str(gid)],"grupos suplementares inesperados")
                effective(pid,name,site,"password" if site==a else "key")
            require(not getent(pid,"passwd","nobody",success=False),"identidade externa projetada")
            require(Path("/etc/passwd").read_bytes()==host_passwd and admin_snapshot([a.user,b.user])==before,"NSS administrativo mudou")
            print("OK synthetic short-name NSS, UID/GID/initgroups, per-user effective SSH policy and host identity unchanged.",flush=True)
            af=tmp/"a";bf=tmp/"b";af.write_bytes(b"fixture A");bf.write_bytes(b"fixture B")
            acopy=tmp/"acopy"
            client("aliasalpha",known,"put "+str(af)+" /public/a\nget /public/a "+str(acopy)+"\nquit\n",password=secret,askpass=askpass)
            client("aliasbeta",known,"put "+str(bf)+" /public/b\n",key=key)
            require(acopy.read_bytes()==af.read_bytes() and (CHROOT/a.user/"public/a").stat().st_uid==sites[0][1]
                    and (CHROOT/b.user/"public/b").stat().st_uid==sites[1][1],"upload alias sem UID original")
            client("aliasbeta",known,"get /public/a "+str(tmp/"cross")+"\n",key=key,success=False)
            require(not (tmp/"cross").exists(),"acesso cruzado confirmado")
            client("aliasbeta",known,"",key=key,shell=True,success=False)
            controller("stop")
            # A password projection missing at startup must NOT fall back to
            # host/canonical NSS or auth. This is a synthetic failed startup.
            (VOLATILE/"passwords").unlink()
            controller("start",success=None)
            deadline=time.monotonic()+8
            while run("/usr/bin/systemctl","is-active",UNIT,success=None).strip() not in ("failed","inactive"):
                require(time.monotonic()<deadline,"daemon iniciou sem projeção de senha")
                time.sleep(.15)
            require(not run("/usr/bin/ss","-H","-ltn","sport = :"+str(PORT)).strip(),"listener sem projeção")
            controller("stop",success=None)
            require((CONFIG/"passwords").read_text()==a.user+":"+hashed+"\n","senha canônica mudou em falha de partida")
            print("OK missing volatile credential refused before listener, canonical credential preserved.",flush=True)
            # Revogar A sem tocar em arquivos nem em B.
            only_b={b.slug:names[b.slug]}
            configure(sites,[(b,"key")],only_b,{})
            startup();client("aliasalpha",known,"ls /\nquit\n",password=secret,askpass=askpass,success=False)
            client("aliasbeta",known,"ls /public\n",key=key)
            controller("stop")
            # Restore canonical names with the original authentication choices.
            canonical={site.slug:(site.domain,uid,gid,site.user) for site,uid,gid in sites}
            configure(sites,entries,canonical,{a.user:hashed});startup()
            client(a.user,known,"ls /public\nquit\n",password=secret,askpass=askpass)
            client(b.user,known,"ls /public\n",key=key)
            require((CHROOT/a.user/"public/a").read_bytes()==af.read_bytes()
                    and (CHROOT/b.user/"public/b").read_bytes()==bf.read_bytes()
                    and Path("/etc/passwd").read_bytes()==host_passwd
                    and admin_snapshot([a.user,b.user])==before,"rollback sintético mudou dados/SSH administrativo")
            # Reuse the same synthetic identities and actual credentials
            # to exercise the production private tmpfs material path.
            controller("stop")
            configure(sites,entries,names,{a.user:hashed})
            production="vps-control-sftp.service"
            unit_file=Path("/etc/systemd/system")/production
            require(not os.path.lexists(unit_file),"unidade de prova ocupada")
            fixed(unit_file,"[Unit]\nDescription=Disposable private tmpfs SFTP\n[Service]\nType=simple\nUMask=0077\nRuntimeDirectory=vps-control-sftp\nRuntimeDirectoryMode=0755\nPrivateMounts=yes\nEnvironment=VPS_CONTROL_CI_DISPOSABLE=1\n"
                  "ExecStart=/usr/bin/python3 -I -B /repo/tests/integration/site_sftp_alias_tmpfs_fixture.py\n",0o644)
            try:
                run("/usr/bin/systemctl","daemon-reload")
                run("/usr/bin/systemctl","start",production)
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    try:
                        with socket.create_connection(("127.0.0.1",PORT),timeout=.3):break
                    except OSError:time.sleep(.15)
                else:raise RuntimeError("listener de tmpfs privado ausente")
                projected=Path("/run/vps-control-sftp/.login-projection")
                require(projected.is_dir() and not any(projected.iterdir())
                        and (CONFIG/"passwords").read_text()==a.user+":"+hashed+"\n",
                        "material temporário escapou do namespace")
                client("aliasalpha",known,"ls /public\nquit\n",password=secret,askpass=askpass)
                client("aliasbeta",known,"ls /public\n",key=key)
                require(Path("/etc/passwd").read_bytes()==host_passwd and admin_snapshot([a.user,b.user])==before,
                        "NSS administrativo alterado")
                print("OK production private tmpfs real SFTP key/password; host directory empty and canonical material preserved.",flush=True)
            except BaseException:
                log=run("/usr/bin/journalctl","--no-pager","-u",production,"-n","30","-o","cat",success=None)
                print("Private tmpfs fixture journal:\n"+safe(log,redactions)[-5000:],file=sys.stderr,flush=True)
                raise
            finally:
                run("/usr/bin/systemctl","stop",production,success=None)
                unit_file.unlink(missing_ok=True);run("/usr/bin/systemctl","daemon-reload")

        print("OK real namespace SFTP alias/password/key, UID and chroot isolation, revocation and canonical rollback; admin unchanged.",flush=True)
    except BaseException:
        # Diagnostic from our exact synthetic unit only. Bounded and redacted.
        log=run("/usr/bin/journalctl","--no-pager","-u",UNIT,"-n","32","-o","cat",success=None)
        print("Synthetic unit journal:\n"+safe(log,redactions)[-5000:],file=sys.stderr,flush=True)
        raise
    finally:
        controller("stop",success=None)
        if UNIT_PATH.exists():UNIT_PATH.unlink();run("/usr/bin/systemctl","daemon-reload")
        if POLICY.exists():POLICY.unlink()
        for path in (CONFIG,CHROOT,PROJECTION,VOLATILE):
            if path.exists():shutil.rmtree(path)
        for site in reversed(created):run("/usr/sbin/userdel",site.user)

if __name__=="__main__":smoke()
