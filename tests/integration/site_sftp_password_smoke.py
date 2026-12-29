"""Real OpenSSH/PAM login test in a disposable Debian GitHub CI container.

Never run on a VPS. Does not use systemd, host data or external listeners.
Creates two locked synthetic accounts and chroot trees, tests actual
password/key authentication, mode switch and revocation. No credentials
or hashes in output; the real worker/mount and external endpoint still
require separate QA acceptance.
"""
import os,sys,subprocess,tempfile,secrets,socket,time,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_specs import SiteSpec
from site_sftp_plan import ROOT,KEYS,HOSTKEY
from site_sftp_password_pam import package_proof,admin_snapshot
from site_sftp_auth_policy import config,pam_config,PAM_SERVICE
from site_sftp_registry import fingerprint
from site_sftp_mixed_inventory import change
from site_sftp_mixed_sshd import verify_live
from site_hosting_transaction import require

CONFIG=Path(HOSTKEY).parent
POLICY=Path("/etc/pam.d")/PAM_SERVICE
CHROOT=Path(ROOT)


def run(args,*,input=None,env=None,success=True,timeout=20):
    result=subprocess.run(args,input=input,capture_output=True,env=env,timeout=timeout)
    if success is not None:require((result.returncode==0)==success,"resultado do cliente/fixture inesperado")
    return result.stdout


def write(path,body,mode):
    with path.open("xb") as stream:stream.write(body)
    path.chmod(mode)


def setup_account(site):
    run(["/usr/sbin/useradd","--system","--user-group","--no-create-home",
         "--home-dir","/nonexistent","--shell","/usr/sbin/nologin",site.user])
    import pwd
    info=pwd.getpwnam(site.user)
    root=CHROOT/site.user;root.mkdir(mode=0o755);root.chmod(0o755)
    public=root/"public";public.mkdir(mode=0o755);os.chown(public,info.pw_uid,info.pw_gid)
    return info.pw_uid,info.pw_gid


def start():
    process=subprocess.Popen(["/usr/sbin/sshd","-D","-e","-f",str(CONFIG/"sshd_config")],
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        require(process.poll() is None,"sshd descartavel nao iniciou")
        try:
            with socket.create_connection(("127.0.0.1",2222),timeout=.25):return process
        except OSError:time.sleep(.1)
    process.terminate();process.wait(timeout=5)
    raise RuntimeError("listener descartavel indisponivel")


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate();process.wait(timeout=8)


def projected(records,hashes):
    from site_sftp_mixed_inventory import render
    plan=render(records,hashes)
    # Disposable fixture only: all paths belong to this test. No live
    # registry or worker here; the lifecycle filesystem layer has separate tests.
    for file in [CONFIG/"sshd_config",CONFIG/"passwords",*Path(KEYS).iterdir()]:
        file.unlink(missing_ok=True)
    write(CONFIG/"sshd_config",plan["config"].encode(),0o600)
    for user,key in plan["keys"].items():write(Path(KEYS)/user,key.encode(),0o644)
    if "passwords" in plan:write(CONFIG/"passwords",plan["passwords"].encode(),0o600)
    verify_live(records)


def sftp(site,known,commands,*,key=None,password=None,askpass=None,success=True):
    options=["/usr/bin/sftp","-q","-P","2222","-o","ConnectTimeout=5","-o","ConnectionAttempts=1",
             "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
             "-o","GlobalKnownHostsFile=/dev/null","-o","IdentitiesOnly=yes"]
    env=dict(os.environ)
    if key is not None:
        options+=["-b","-","-o","BatchMode=yes","-o","PreferredAuthentications=publickey","-i",str(key)]
    else:
        options+=["-o","BatchMode=no","-o","PreferredAuthentications=password","-o","PubkeyAuthentication=no",
                  "-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1"]
        env.update(SSH_ASKPASS=str(askpass),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",VPS_TEST_PASSWORD=password)
    return run([*options,site.user+"@127.0.0.1"],input=commands.encode(),env=env,success=success)


def smoke():
    require(os.geteuid()==0 and os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1"
            and os.environ.get("GITHUB_ACTIONS")=="true" and Path("/proc/1/comm").read_text().strip()!="systemd",
            "ensaio restrito a container CI descartavel")
    require(not any(os.path.lexists(p) for p in (CONFIG,CHROOT,POLICY)),"recursos de ensaio ja existem")
    package_proof()
    a=SiteSpec("sftphashqa","sftphashqa.test",local=True);b=SiteSpec("sftpkeyqa","sftpkeyqa.test",local=True)
    import pwd
    for site in (a,b):
        try:pwd.getpwnam(site.user)
        except KeyError:continue
        raise RuntimeError("conta de ensaio existente")
    created=[];process=None
    try:
        CONFIG.mkdir(mode=0o755);CONFIG.chmod(0o755);Path(KEYS).mkdir(mode=0o755);Path(KEYS).chmod(0o755)
        CHROOT.mkdir(parents=True,mode=0o755);CHROOT.chmod(0o755)
        for path in (Path("/run/sshd"),Path("/run/vps-control-sftp")):path.mkdir(mode=0o755,exist_ok=True)
        write(POLICY,pam_config().encode(),0o644)
        uid_a,gid_a=setup_account(a);created.append(a)
        uid_b,gid_b=setup_account(b);created.append(b)
        before=admin_snapshot([a.user,b.user])
        with tempfile.TemporaryDirectory(prefix="cdns-sftp-password-") as tmp:
            tmp=Path(tmp);key_a=tmp/"keya";key_b=tmp/"keyb";known=tmp/"known"
            for key in (Path(HOSTKEY),key_a,key_b):
                run(["/usr/bin/ssh-keygen","-q","-t","ed25519","-N","","-f",str(key)])
            from site_sftp_sshd import verify_hostkey
            # Strip public-key comments and retain exact known host key.
            from site_sftp_plan import public_key
            for key in (Path(HOSTKEY),):
                pub=key.with_suffix(".pub");pub.write_text(public_key(pub.read_text().rstrip("\n")));pub.chmod(0o644)
            known.write_text("[127.0.0.1]:2222 "+verify_hostkey(Path(HOSTKEY)));known.chmod(0o600)
            askpass=tmp/"askpass";write(askpass,b'#!/bin/sh\nprintf "%s\\n" "$VPS_TEST_PASSWORD"\n',0o700)
            secret=secrets.token_urlsafe(24);wrong=secrets.token_urlsafe(24)
            hashed=run(["/usr/bin/php8.4","-r",'echo password_hash(stream_get_contents(STDIN),PASSWORD_BCRYPT,["cost"=>12]);'],
                       input=secret.encode()).decode("ascii")
            records=change(change([],a,uid_a,gid_a,"password",hashed),b,uid_b,gid_b,"key",key_b.with_suffix(".pub").read_text().rstrip("\n"))
            projected(records,{a.user:hashed});process=start()
            source=tmp/"a.txt";source.write_bytes(b"password fixture")
            downloaded=tmp/"a-copy"
            sftp(a,known,"put "+str(source)+" /public/a.txt\nget /public/a.txt "+str(downloaded)+"\nquit\n",
                 password=secret,askpass=askpass)
            require((CHROOT/a.user/"public/a.txt").read_bytes()==source.read_bytes()
                    and (CHROOT/a.user/"public/a.txt").stat().st_uid==uid_a
                    and downloaded.read_bytes()==source.read_bytes(),"upload/download senha nao confirmado")
            source_b=tmp/"b.txt";source_b.write_bytes(b"key fixture")
            sftp(b,known,"put "+str(source_b)+" /public/b.txt\n",key=key_b)
            cross=tmp/"cross"
            sftp(a,known,"get /public/b.txt "+str(cross)+"\nquit\n",password=secret,askpass=askpass,success=None)
            require(not cross.exists(),"acesso cruzado inesperado")
            sftp(b,known,"get /public/a.txt "+str(cross)+"\n",key=key_b,success=False)
            sftp(a,known,"ls /\nquit\n",password=wrong,askpass=askpass,success=False)
            sftp(a,known,"ls /\n",key=key_a,success=False)
            # Restart resets test-only rate-limiter state for independent denials.
            stop(process);process=start()
            sftp(b,known,"ls /\nquit\n",password=secret,askpass=askpass,success=False)
            # Password-authenticated user cannot execute a shell.
            env=dict(os.environ,SSH_ASKPASS=str(askpass),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",VPS_TEST_PASSWORD=secret)
            run(["/usr/bin/ssh","-T","-p","2222","-o","PreferredAuthentications=password","-o","PubkeyAuthentication=no",
                 "-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1",
                 "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
                 "-o","GlobalKnownHostsFile=/dev/null",a.user+"@127.0.0.1","id"],env=env,success=False)
            stop(process);process=None
            # Replace password mode by key: previous password no longer works.
            records=change(records,a,uid_a,gid_a,"key",key_a.with_suffix(".pub").read_text().rstrip("\n"))
            projected(records,{});process=start()
            sftp(a,known,"ls /public\n",key=key_a)
            sftp(a,known,"ls /\nquit\n",password=secret,askpass=askpass,success=False)
            stop(process);process=None
            records=change(records,a,uid_a,gid_a)
            projected(records,{});process=start()
            sftp(a,known,"ls /\n",key=key_a,success=False)
            sftp(b,known,"ls /public\n",key=key_b)
            require(admin_snapshot([a.user,b.user])==before,"SSH administrativo ou senha Unix alterados")
        print("OK SFTP CI: senha/chave, upload/download, isolamento, troca, revogacao, shell negado, SSH administrativo preservado.")
    finally:
        stop(process)
        if POLICY.exists():POLICY.unlink()
        if CONFIG.exists():shutil.rmtree(CONFIG)
        if CHROOT.exists():shutil.rmtree(CHROOT)
        for site in reversed(created):run(["/usr/sbin/userdel",site.user])


if __name__=="__main__":smoke()
