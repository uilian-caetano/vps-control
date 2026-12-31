"""Disposable-only kernel admission proof, no live server activation.

Run as root in a dedicated Debian Docker --network none container with
NET_ADMIN and SYS_ADMIN. Uses reserved documentation networks, fixed names
and no default route. This is not a production firewall executor.
"""
import os
import json
import pwd
import secrets
import tempfile
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_plan import proposal,firewall_candidate,timed_fixture_batch
from site_sftp_external_guard_probe import prove as prove_guard
from site_sftp_external_projection import scoped_users
from site_sftp_external_guard_probe import LIVE_TABLE
from site_sftp_external_marker_io import ROOT,NAME,read,verify_envelope,boot_digest,now_ns
from site_sftp_external_transaction import material
from site_sftp_external_lease import marker

TABLE="cdns_sftp_ingress_fixture"
NAMES=("cdns-sftp-allowed","cdns-sftp-denied")
PORT=2222
SERVER="192.0.2.10"
ALLOWED="192.0.2.11"
DENIED="198.51.100.11"

def run(*args, body=None, check=True):
    return subprocess.run(args,input=body,text=True,capture_output=True,timeout=15,check=check)

def require(value, message):
    if not value:raise RuntimeError(message)

def scope():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0
            and Path("/.dockerenv").is_file()
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},
            "isolated network-none container required")
    require(not run("ip","-4","route","show","default").stdout.strip(),"unexpected default route")
    require(not run("ip","-6","route","show","default").stdout.strip(),"unexpected IPv6 route")

def listener(address,port,family,seen):
    s=socket.socket(family,socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    if family==socket.AF_INET6:s.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1)
    s.bind((address,port));s.listen(5);s.settimeout(.2)
    def serve():
        while True:
            try:c,remote=s.accept()
            except socket.timeout:continue
            except OSError:return
            with c:
                seen.append((port,remote[0]));c.sendall(b"cdns-fixture\n")
    threading.Thread(target=serve,daemon=True).start()
    return s

def probe(ns,address,port,allowed):
    code=("import socket,sys; "
          "s=socket.create_connection((sys.argv[1],int(sys.argv[2])),timeout=1.5); "
          "assert s.recv(64)==b'cdns-fixture\\n'; s.close()")
    command=(["ip","netns","exec",ns] if ns else [])+[sys.executable,"-c",code,address,str(port)]
    result=run(*command,check=False)
    require((result.returncode==0)==allowed,"unexpected network admission: "+str((ns,address,port,allowed)))

def exercise_ssh():
    """Real OpenSSH only in the network-none synthetic fixture.
    The deployed SFTP worker is not touched. This intentionally uses a
    separate synthetic account, generated hostkey and password.
    """
    name="qaexternal";other="qaother"
    for login in (name,other):
        try:pwd.getpwnam(login);raise RuntimeError("synthetic user collision")
        except KeyError:pass
    root=Path(tempfile.mkdtemp(prefix="cdns-sftp-external-",dir="/opt"))
    root.chmod(0o755)
    made=[];daemon=None;log=None
    try:
        for login in (name,other):
            run("useradd","--system","--user-group","--no-create-home","--shell","/usr/sbin/nologin",login);made.append(login)
        owner=pwd.getpwnam(name);other_owner=pwd.getpwnam(other)
        password=secrets.token_urlsafe(24)
        run("chpasswd",body=name+":"+password+"\n"+other+":"+secrets.token_urlsafe(24)+"\n")
        private=root/"private";private.mkdir(mode=0o700)
        chroot=root/"chroot";chroot.mkdir(mode=0o755)
        public=chroot/"public";public.mkdir(mode=0o750);os.chown(public,owner.pw_uid,owner.pw_gid)
        other_chroot=root/"other-chroot";other_chroot.mkdir(mode=0o755)
        other_public=other_chroot/"public";other_public.mkdir(mode=0o750);os.chown(other_public,other_owner.pw_uid,other_owner.pw_gid)
        run("ssh-keygen","-q","-t","ed25519","-N","","-f",str(private/"host"))
        run("ssh-keygen","-q","-t","ed25519","-N","","-f",str(private/"client"))
        key=root/"authorized_keys";key.write_bytes((private/"client.pub").read_bytes());key.chmod(0o644)
        known=private/"known";host_public=(private/"host.pub").read_text().strip();known.write_text("["+SERVER+"]:2222 "+host_public+"\n[127.0.0.1]:2222 "+host_public+"\n");known.chmod(0o600)
        askpass=private/"askpass";askpass.write_text('#!/bin/sh\nprintf "%s\\n" "$CDNS_SFTP_TEST_PASSWORD"\n');askpass.chmod(0o700)
        # The container mounts /run and /tmp noexec; keep the synthetic
        # askpass in the private /opt fixture and verify it without output.
        test_env=dict(os.environ,CDNS_SFTP_TEST_PASSWORD=password)
        askcheck=subprocess.run([str(askpass)],capture_output=True,text=True,timeout=3,env=test_env)
        require(askcheck.returncode==0 and askcheck.stdout==password+"\n","fixture askpass cannot execute")
        endpoint=proposal(enabled=True,address=SERVER,observed_addresses=[SERVER],clients=[ALLOWED])
        names={name:(name+".test",owner.pw_uid,owner.pw_gid,name),other:(other+".test",other_owner.pw_uid,other_owner.pw_gid,other)}
        users=" ".join(scoped_users(names,endpoint,{name:[ALLOWED]}))
        cfg=private/"sshd_config"
        cfg.write_text(f"""Port 2222
ListenAddress {SERVER}
ListenAddress 127.0.0.1
AddressFamily inet
HostKey {private/'host'}
PidFile {private/'pid'}
UsePAM yes
PermitRootLogin no
PasswordAuthentication yes
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey password
PubkeyAcceptedAlgorithms ssh-ed25519
PermitEmptyPasswords no
StrictModes yes
AllowUsers {users}
AuthorizedKeysFile {key}
ChrootDirectory {chroot}
DisableForwarding yes
AllowTcpForwarding no
AllowAgentForwarding no
X11Forwarding no
PermitTunnel no
PermitTTY no
PermitUserEnvironment no
PermitUserRC no
MaxAuthTries 3
MaxSessions 1
LoginGraceTime 20
MaxStartups 3:30:10
Subsystem sftp internal-sftp
ForceCommand internal-sftp -d /public -u 0077 -P symlink,hardlink
Match User {other}
    ChrootDirectory {other_chroot}
""");cfg.chmod(0o600)
        Path("/run/sshd").mkdir(mode=0o755,exist_ok=True)
        run("/usr/sbin/sshd","-t","-f",str(cfg))
        effective=run("/usr/sbin/sshd","-T","-f",str(cfg),"-C","user="+name+",host=localhost,addr="+ALLOWED).stdout
        require("listenaddress "+SERVER+":2222" in effective and "disableforwarding yes" in effective
                and "permitrootlogin no" in effective and "forcecommand internal-sftp" in effective,"effective policy unexpected")
        log=(private/"sshd.log").open("w")
        daemon=subprocess.Popen(["/usr/sbin/sshd","-D","-e","-f",str(cfg)],stdout=subprocess.DEVNULL,stderr=log)
        deadline=time.monotonic()+5
        while True:
            require(daemon.poll() is None,"synthetic sshd exited")
            if SERVER+":2222" in run("ss","-H","-ltn","sport = :2222").stdout:break
            require(time.monotonic()<deadline,"sshd listener absent");time.sleep(.05)
        upload=private/"upload";upload.write_bytes(b"cdns network synthetic\n")
        download=private/"download"
        opts=["-o","IdentitiesOnly=yes","-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
              "-o","GlobalKnownHostsFile=/dev/null","-o","ConnectTimeout=2","-o","ConnectionAttempts=1"]
        def client(ns, commands, *, use_password=False, success=True, login=name, address=SERVER):
            options=list(opts);env=os.environ.copy()
            if use_password:
                options+=["-o","BatchMode=no","-o","PreferredAuthentications=password","-o","PubkeyAuthentication=no",
                          "-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1"]
                env.update(SSH_ASKPASS=str(askpass),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",CDNS_SFTP_TEST_PASSWORD=password)
            else:options+=["-o","BatchMode=yes","-o","PreferredAuthentications=publickey","-i",str(private/"client"),"-b","-"]
            prefix=["ip","netns","exec",ns] if ns else []
            r=subprocess.run(prefix+["/usr/bin/sftp","-P","2222",*options,login+"@"+address],
                              input=commands,text=True,capture_output=True,timeout=12,env=env)
            if (r.returncode==0)!=success:
                print("synthetic SFTP client status",r.returncode,"password mode",use_password,
                      r.stderr.replace(password,"[redacted]")[-1500:],flush=True)
                log.flush()
                print("synthetic sshd log",(private/"sshd.log").read_text().replace(password,"[redacted]")[-3000:],flush=True)
                raise RuntimeError("synthetic sftp result unexpected")
            return r.stdout
        out=client(NAMES[0],f"pwd\nls -1 /\nput {upload} synthetic.txt\nget synthetic.txt {download}\nbye\n")
        require("/public" in out and download.read_bytes()==upload.read_bytes()
                and (public/"synthetic.txt").read_bytes()==upload.read_bytes(),"key transfer mismatch")
        out=client(NAMES[0],"pwd\nls -1 /\nbye\n",use_password=True)
        require("/public" in out,"password login did not prove chroot")
        # The second valid key/account works locally with its own chroot,
        # but remains denied from the allowed external source solely by
        # the per-site AllowUsers source policy; firewall permits source.
        second=client(None,"pwd\nls -1 /public\nbye\n",login=other,address="127.0.0.1")
        require("/public" in second and "synthetic.txt" not in second,"local second chroot not isolated")
        client(NAMES[0],"pwd\n",login=other,success=False)
        print("OK allowed external source cannot authenticate a different local-only site.",flush=True)
        client(NAMES[0],"ls /data\n",success=False)
        client(NAMES[1],"pwd\n",success=False)
        shell=run("ip","netns","exec",NAMES[0],"/usr/bin/ssh","-T","-p","2222",*opts,
                  "-o","BatchMode=yes","-i",str(private/"client"),name+"@"+SERVER,"id",check=False)
        require(shell.returncode!=0,"shell accepted")
        client(NAMES[0],"rm /public/synthetic.txt\nbye\n")
        require(not (public/"synthetic.txt").exists(),"test file not removed")
        print("OK real disposable external SFTP source restriction, key/password, verified hostkey, transfer, chroot and shell refusal.",flush=True)
    finally:
        if daemon is not None:
            daemon.terminate()
            try:daemon.wait(timeout=5)
            except subprocess.TimeoutExpired:daemon.kill();daemon.wait(timeout=5)
        if log is not None:log.close()
        for login in reversed(made):run("userdel",login)
        # No recursive unlink of unmanaged paths: this folder is created
        # exclusively here, fixed under /opt and only synthetic material.
        require(root.parent==Path("/opt") and root.name.startswith("cdns-sftp-external-") and root.resolve()==root,"fixture path diverged")
        import shutil
        shutil.rmtree(root)

def exercise_marker(plan):
    """Real /run ownership and real nft proof inside disposable container only."""
    require(not os.path.lexists(ROOT),"marker fixture collision")
    raw=run("nft","-j","-n","list","tables").stdout
    require(LIVE_TABLE not in raw,"marker guard fixture collision")
    created=False;root=False
    try:
        body=timed_fixture_batch(plan,60,table_name=LIVE_TABLE)
        run("nft","-c","-f","-",body=body)
        run("nft","-f","-",body=body);created=True
        g=prove_guard(run("nft","-j","-n","list","table","inet",LIVE_TABLE).stdout,
                      plan,timeout=60,table_name=LIVE_TABLE)
        m=material(plan,"a"*64,generation="b"*64,release="c"*64,protected="d"*64,boot=boot_digest(),seconds=60)
        envelope={"marker":marker(m,g,"1"*32,now_ns()),"grants":{"synthetic":[ALLOWED]}}
        ROOT.mkdir(mode=0o700);root=True
        path=ROOT/NAME
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as f:json.dump(envelope,f)
        require(read()==envelope and verify_envelope(envelope,plan=m)==g,"real marker/guard proof failed")
        path.chmod(0o644)
        try:read()
        except (RuntimeError,ValueError):pass
        else:raise RuntimeError("world-readable marker accepted")
        path.chmod(0o600)
        path.unlink();path.symlink_to("/etc/hostname")
        try:read()
        except OSError:pass
        else:raise RuntimeError("symlink marker accepted")
        path.unlink()
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as f:f.write('{"marker":{},"marker":{},"grants":{}}')
        try:read()
        except (RuntimeError,ValueError):pass
        else:raise RuntimeError("duplicate marker key accepted")
        path.unlink()
        run("nft","flush","set","inet",LIVE_TABLE,"clients4")
        require(prove_guard(run("nft","-j","-n","list","table","inet",LIVE_TABLE).stdout,
                            plan,timeout=60,active=False,table_name=LIVE_TABLE)==g,"explicit fence changed guard identity")
        print("OK real root-private marker, boot and live guard proof; insecure markers refused; explicit fence retains handles.",flush=True)
    finally:
        if root:
            if os.path.lexists(ROOT/NAME):(ROOT/NAME).unlink()
            ROOT.rmdir()
        if created:run("nft","delete","table","inet",LIVE_TABLE)


def main():
    scope()
    existing=run("nft","list","table","inet",TABLE,check=False)
    require(existing.returncode!=0,"fixture table already exists")
    require(not run("ip","netns","list").stdout.strip(),"existing namespaces")
    created=[];interfaces=[];sockets=[];seen=[];table=False
    try:
        for i,ns in enumerate(NAMES):
            left,right="cdns-sf"+str(i),"cdns-cl"+str(i)
            run("ip","netns","add",ns);created.append(ns)
            run("ip","link","add",left,"type","veth","peer","name",right);interfaces.append(left)
            run("ip","link","set",right,"netns",ns)
            local,client=(("192.0.2.10/24","192.0.2.11/24") if not i else ("198.51.100.10/24","198.51.100.11/24"))
            run("ip","addr","add",local,"dev",left);run("ip","link","set",left,"up")
            run("ip","netns","exec",ns,"ip","addr","add",client,"dev",right)
            run("ip","netns","exec",ns,"ip","link","set",right,"up")
            run("ip","netns","exec",ns,"ip","link","set","lo","up")
        run("ip","netns","exec",NAMES[1],"ip","route","add",SERVER+"/32","via","198.51.100.10")
        require(not run("ip","-4","route","show","default").stdout.strip(),"route leak")
        plan=proposal(enabled=True,address=SERVER,observed_addresses=[SERVER],clients=[ALLOWED])
        body=firewall_candidate(plan)
        run("nft","-c","-f","-",body=body)
        run("nft","-f","-",body=body);table=True
        exact=prove_guard(run("nft","-j","-n","list","table","inet",TABLE).stdout,plan)
        print("OK exact nft JSON table, set, chain, rules and handles verified.",flush=True)
        # Only after the guard is installed create the synthetic listeners.
        sockets.append(listener(SERVER,PORT,socket.AF_INET,seen))
        sockets.append(listener("127.0.0.1",PORT,socket.AF_INET,seen))
        sockets.append(listener("::1",PORT,socket.AF_INET6,seen))
        sockets.append(listener(SERVER,PORT+1,socket.AF_INET,seen))
        probe(NAMES[0],SERVER,PORT,True)
        probe(NAMES[1],SERVER,PORT,False)
        probe(None,"127.0.0.1",PORT,True)
        probe(None,"::1",PORT,False)
        probe(NAMES[1],SERVER,PORT+1,True)
        require((PORT,ALLOWED) in seen and (PORT,DENIED) not in seen
                and (PORT,"127.0.0.1") in seen and (PORT+1,DENIED) in seen,
                "accepted remote addresses not proved")
        print("OK real kernel admission: exact allowed IPv4/local, denied other IPv4/IPv6, unrelated port unaffected.",flush=True)
        for sock in sockets:sock.close()
        sockets.clear()
        # Wait for the local mock accept threads to exit before reusing the
        # same exact port with OpenSSH; keep the firewall in place.
        deadline=time.monotonic()+3
        while run("ss","-H","-ltn","sport = :2222").stdout.strip():
            require(time.monotonic()<deadline,"mock listener did not close");time.sleep(.05)
        exercise_ssh()
        require(prove_guard(run("nft","-j","-n","list","table","inet",TABLE).stdout,plan)==exact,
                "guard ownership or expression changed")
        require(not run("ss","-H","-ltn","sport = :2222").stdout.strip(),"real fixture listener not closed")
        run("nft","delete","table","inet",TABLE);table=False
        # Second exact disposable table: kernel expiration, no manual rule
        # removal or timer needed to refuse external source.
        timed=timed_fixture_batch(plan,5)
        run("nft","-c","-f","-",body=timed)
        run("nft","-f","-",body=timed);table=True
        initial=prove_guard(run("nft","-j","-n","list","table","inet",TABLE).stdout,plan,timeout=5)
        print("OK exact active timed guard handles and expiration verified.",flush=True)
        sockets.append(listener(SERVER,PORT,socket.AF_INET,seen))
        sockets.append(listener("127.0.0.1",PORT,socket.AF_INET,seen))
        sockets.append(listener(SERVER,PORT+1,socket.AF_INET,seen))
        probe(NAMES[0],SERVER,PORT,True)
        time.sleep(6)
        probe(NAMES[0],SERVER,PORT,False)
        probe(None,"127.0.0.1",PORT,True)
        probe(NAMES[1],SERVER,PORT+1,True)
        require(prove_guard(run("nft","-j","-n","list","table","inet",TABLE).stdout,plan,timeout=5,active=False)==initial,
                "expired guard not exact same owned identity")
        print("OK expired timed guard retains exact rules and handles.",flush=True)
        print("OK kernel source timeout closes external traffic without changing local or other ports.",flush=True)
        # Close listeners BEFORE removing the admission barrier.
        for sock in sockets:sock.close()
        sockets.clear()
        run("nft","delete","table","inet",TABLE);table=False
        exercise_marker(plan)
    finally:
        for sock in sockets:sock.close()
        if table:run("nft","delete","table","inet",TABLE)
        for iface in reversed(interfaces):run("ip","link","delete",iface)
        for ns in reversed(created):run("ip","netns","delete",ns)
        scope()

if __name__=="__main__":main()
