"""Real mixed-auth smoke on the installed QA VPS, fabricated accounts only.

Explicit root invocation; requires two compatible release revisions,
prepared PAM/ingress, empty SFTP inventory and idle queue. Holds the
maintenance/account locks throughout the fixture. No external listener,
actual site, Linux password, DNS or admin SSH edit. Do not run unattended
or on production. Failure preserves root-private evidence for review.
"""
import argparse,base64,json,os,secrets,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind_site_inventory as inventory
import provision_site_account as accounts
from site_specs import SiteSpec
from site_publication_inventory import load
from site_sftp_qa_smoke import qa_boundary,locked,create_fixture,job,sftp,client_options,retire
from site_sftp_mixed_lifecycle import mutate_locked,Runtime,histories
from site_sftp_mixed_store import read_registry
from site_sftp_identity import STATE
from site_sftp_password_ready import REPORTS,FLAGS,prerequisites
from site_sftp_password_pam import admin_snapshot
from site_sftp_password_ingress import PUBLIC,PURPOSE
from cloudflare_ingress import openssl
from site_sftp_sshd import verify_hostkey,HOST
from site_hosting_transaction import require,directory,journal,sync_directory
from github_qa_deploy import pending_jobs
import site_sftp_systemd as system


def password_envelope(password,target):
    result=subprocess.run(["/usr/bin/php8.4","-r",
                           'echo password_hash(stream_get_contents(STDIN),PASSWORD_BCRYPT,["cost"=>12]);'],
                          input=password.encode("ascii"),capture_output=True,check=True,timeout=12)
    from site_sftp_auth_policy import password_hash
    hashed=password_hash(result.stdout.decode("ascii"))
    raw=json.dumps({"purpose":PURPOSE,"slug":target.site.slug,"fingerprint":target.fingerprint,"hash":hashed},
                   separators=(",",":")).encode("ascii")
    body=openssl("pkeyutl","-encrypt","-pubin","-inkey",str(PUBLIC),"-pkeyopt","rsa_padding_mode:oaep",input_data=raw)
    require(len(body)==384,"envelope fixture invalido")
    return base64.b64encode(body).decode("ascii")


def password_client(site,password,known,askpass,commands,*,success=None):
    env=dict(os.environ,SSH_ASKPASS=str(askpass),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",VPS_TEST_PASSWORD=password)
    result=subprocess.run(["/usr/bin/sftp","-q","-P","2222","-o","ConnectTimeout=5","-o","ConnectionAttempts=1",
                           "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
                           "-o","GlobalKnownHostsFile=/dev/null","-o","BatchMode=no","-o","PreferredAuthentications=password",
                           "-o","PubkeyAuthentication=no","-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1",
                           site.user+"@127.0.0.1"],input=commands,text=True,capture_output=True,timeout=20,env=env)
    if success is not None:require((result.returncode==0)==success,"resultado SFTP senha divergente")
    return result.stdout


def password_shell_denied(site,password,known,askpass):
    env=dict(os.environ,SSH_ASKPASS=str(askpass),SSH_ASKPASS_REQUIRE="force",DISPLAY=":99",VPS_TEST_PASSWORD=password)
    result=subprocess.run(["/usr/bin/ssh","-T","-p","2222","-o","ConnectTimeout=5","-o","PreferredAuthentications=password",
                           "-o","PubkeyAuthentication=no","-o","KbdInteractiveAuthentication=no","-o","NumberOfPasswordPrompts=1",
                           "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
                           "-o","GlobalKnownHostsFile=/dev/null",site.user+"@127.0.0.1","id"],
                          capture_output=True,timeout=15,env=env)
    require(result.returncode!=0,"terminal SSH permitido")


def await_idle():
    if not read_registry(STATE):return
    deadline=time.monotonic()+12
    while True:
        try:system.assert_idle();return
        except (OSError,RuntimeError,subprocess.SubprocessError):
            if time.monotonic()>=deadline:raise
            time.sleep(.25)


def grant(target,method,credential):
    await_idle()
    result=mutate_locked(target.site.slug,target.fingerprint,method,credential,job(),confirm=True)
    require(result.get("status")=="done","operacao fixture nao concluida")


def execute(confirm,*,report_id=None,own_job=None,already_locked=False):
    qa_boundary(confirm)
    from site_publication_journal import JOB
    require((not already_locked and report_id is None and own_job is None)
            or (already_locked and isinstance(own_job,str) and JOB.fullmatch(own_job) and report_id==own_job),
            "protocolo de ensaio invalido")
    def quiet():
        if own_job is None:require(not pending_jobs(),"fila QA ocupada")
        else:
            from site_dependency_maintenance import queue_idle
            queue_idle(own_job)
    def run_locked():
        # No existing tenant access may be interrupted by this test.
        quiet()
        pair=prerequisites();histories(STATE);require(read_registry(STATE)==[],"ensaio exige SFTP vazio")
        Runtime().verify([],{})
        directory(REPORTS.parent)
        if not os.path.lexists(REPORTS):REPORTS.mkdir(mode=0o700)
        directory(REPORTS,private=True)
        # An interrupted earlier smoke is not safe to replay, even if it
        # failed before its first SFTP lifecycle mutation.
        from site_sftp_password_ready import smoke_report
        previous_reports=list(REPORTS.iterdir())
        require(len(previous_reports)<100,"retencao de ensaios exige revisao")
        for prior in previous_reports:
            require(JOB.fullmatch(prior.name),"historico de ensaio divergente")
            smoke_report(prior.name)
        identity=report_id if report_id is not None else job()
        folder=REPORTS/identity
        folder.mkdir(mode=0o700);directory(folder,private=True)
        database=folder/"fixture.sqlite3";report=folder/"report.json"
        sites=[SiteSpec("sftpmix"+secrets.token_hex(4),"sftpmix"+secrets.token_hex(6)+".test",local=True) for _ in range(2)]
        value={"version":1,"status":"preparing","build":f"{pair['active']:06d}","flags":{}}
        journal(report,value,initial=True)
        previous=inventory.DATABASE;targets=[]
        try:
            # Independently prove the two fixture identities do not overlap
            # the real private inventory before switching this process only.
            inventory.safe_database(previous)
            with inventory.connect(previous,True) as db:
                for site in sites:
                    require(db.execute("SELECT 1 FROM sites WHERE slug=? OR primary_domain=?",(site.slug,site.domain)).fetchone() is None
                            and db.execute("SELECT 1 FROM site_domains WHERE domain=?",(site.domain,)).fetchone() is None,
                            "fixture coincide com site real")
            create_fixture(database,sites);inventory.DATABASE=database
            for site in sites:
                accounts.install(site);targets.append(load(site.slug)[0])
            before=admin_snapshot([s.user for s in sites])
            with tempfile.TemporaryDirectory(prefix="sftp-mixed-qa-") as tmp:
                tmp=Path(tmp);keys=[tmp/"a",tmp/"b"];known=tmp/"known_hosts"
                ask=tmp/"askpass";ask.write_text('#!/bin/sh\nprintf "%s\\n" "$VPS_TEST_PASSWORD"\n');ask.chmod(0o700)
                for key in keys:subprocess.run(["/usr/bin/ssh-keygen","-q","-t","ed25519","-N","","-f",str(key)],check=True,timeout=10)
                secret=secrets.token_urlsafe(24);wrong=secrets.token_urlsafe(24)
                grant(targets[0],"password",password_envelope(secret,targets[0]))
                grant(targets[1],"key",keys[1].with_suffix(".pub").read_text().rstrip("\n"))
                known.write_text("[127.0.0.1]:2222 "+verify_hostkey(HOST));known.chmod(0o600)
                a,b=sites
                src=tmp/"a.txt";src.write_text("mixed-password-fixture");download=tmp/"a-copy"
                password_client(a,secret,known,ask,"put "+str(src)+" /public/a.txt\nget /public/a.txt "+str(download)+"\nquit\n",success=True)
                require((Path(a.root)/"a.txt").read_bytes()==src.read_bytes() and download.read_bytes()==src.read_bytes()
                        and (Path(a.root)/"a.txt").stat().st_uid==accounts.read_manifest(accounts.manifest_path(a.slug))["uid"],
                        "upload/download senha divergente")
                value["flags"]["password_login"]=True;value["flags"]["upload_download"]=True
                src_b=tmp/"b.txt";src_b.write_text("mixed-key-fixture")
                sftp(b,keys[1],known,"put "+str(src_b)+" /public/b.txt\n",success=True)
                require((Path(b.root)/"b.txt").read_bytes()==src_b.read_bytes(),"upload chave divergente")
                value["flags"]["key_login"]=True
                cross=tmp/"cross"
                password_client(a,secret,known,ask,"get /public/b.txt "+str(cross)+"\nquit\n")
                require(not cross.exists(),"isolamento senha violado")
                sftp(b,keys[1],known,"get /public/a.txt "+str(cross)+"\n",success=False)
                value["flags"]["isolation"]=True
                password_shell_denied(a,secret,known,ask)
                value["flags"]["shell_denied"]=True
                password_client(a,wrong,known,ask,"ls /\nquit\n",success=False)
                value["flags"]["wrong_password_denied"]=True
                sftp(a,keys[0],known,"ls /\n",success=False)
                # Switch resets the dedicated daemon rate-limiter and proves
                # no fallback to a credential from the previous mode.
                grant(targets[0],"key",keys[0].with_suffix(".pub").read_text().rstrip("\n"))
                sftp(a,keys[0],known,"ls /public\n",success=True)
                password_client(a,secret,known,ask,"ls /\nquit\n",success=False)
                value["flags"]["fallback_denied"]=True;value["flags"]["switch"]=True
                grant(targets[0],None,None)
                sftp(a,keys[0],known,"ls /\n",success=False)
                sftp(b,keys[1],known,"ls /public\n",success=True)
                grant(targets[1],None,None)
                require(read_registry(STATE)==[],"revogacao incompleta")
                Runtime().verify([],{})
                value["flags"]["revocation"]=True
                require(admin_snapshot([s.user for s in sites])==before,"SSH administrativo alterado")
                value["flags"]["admin_unchanged"]=True
            for target in targets:retire(target)
            database.unlink();sync_directory(folder)
            value["flags"]["fixtures_retired"]=True
            require(set(value["flags"])==FLAGS,"evidencias QA incompletas")
            journal(report,{**value,"status":"done"})
            return identity
        except BaseException:
            # Keep any partial fixture and lifecycle evidence for review.
            # Never attempt cleanup/revoke through a failed mutation.
            journal(report,{**value,"status":"review"})
            raise
        finally:inventory.DATABASE=previous
    return run_locked() if already_locked else locked(run_locked)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--confirm-qa",action="store_true");args=parser.parse_args()
    try:print(json.dumps({"status":"done","report":execute(args.confirm_qa)},separators=(",",":")))
    except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError):
        sys.exit("FALHA: ensaio SFTP misto requer revisao; preserve fixture.")
