"""Real systemd fixture in an isolated, network-none disposable Debian container.
Never run on a host, a customer's data or a connected VPS.
The disposable test verifies specific service boundaries, not the full panel.
"""
import json,os,pwd,shutil,sqlite3,stat,subprocess,sys,time
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
APP=Path("/opt/vps-control-panel")
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8","HOME":"/nonexistent"}

def require(ok,message):
    if not ok:raise RuntimeError(message)

def run(*args,timeout=30,success=True):
    proc=subprocess.run(args,check=False,capture_output=True,text=True,timeout=timeout,env=ENV)
    if success is not None:require((proc.returncode==0)==success,"fixture command rejected: "+Path(args[0]).name+" "+proc.stderr[-1800:]+" "+proc.stdout[-800:])
    return proc

def fixed(path,data,mode=0o644):
    require(not os.path.lexists(path),"fixture path occupied")
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o755)
    with path.open("x") as out:out.write(data)
    path.chmod(mode)

def ensure_disposable():
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0 and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd","disposable systemd container required")
    require({p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"network-none fixture required")
    require(not os.path.lexists(APP),"installed panel exists; never use a real VPS")

def copy_code():
    path=APP/"installer/debian";path.mkdir(parents=True,mode=0o755)
    for src in (BASE/"installer/debian").glob("*.py"):
        require(src.is_file() and not src.is_symlink(),"fixture code link refused")
        dest=path/src.name;shutil.copyfile(src,dest);dest.chmod(0o644)
    (APP/"agent/src").mkdir(parents=True,mode=0o755)
    shutil.copyfile(BASE/"agent/src/server.py",APP/"agent/src/server.py")

def release_cross_mount():
    # The independent QA service mounts /opt and /etc/systemd/system as
    # separate writable bind mounts. Reproduce exactly the EXDEV boundary
    # on two synthetic disposable directories; never touch real units.
    a=Path("/opt/cdns-unit-transfer-fixture");b=Path("/etc/systemd/system/cdns-unit-transfer-fixture")
    a.mkdir(mode=0o700);b.mkdir(mode=0o700)
    fixed(b/"probe.service","synthetic probe",0o644)
    fixed(b/"foreign.service","foreign fixture",0o644)
    script=APP/"tests/release_cross_mount_smoke.py"
    fixed(script,'''import errno,os,sys,shutil
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,"/opt/vps-control-panel/installer/debian")
import panel_release as r
a=Path("/opt/cdns-unit-transfer-fixture");b=Path("/etc/systemd/system/cdns-unit-transfer-fixture")
try:(b/"probe.service").rename(a/"probe.service")
except OSError as e:
    assert e.errno==errno.EXDEV,e
else:raise RuntimeError("not distinct writable mount points")
name="vps-control-hosting-worker.service"
old=b"[Service]\\nTimeoutStartSec=210\\nNoNewPrivileges=yes\\n"
unit=b/name;unit.write_bytes(old);unit.chmod(0o644)
panel=Mock(APP=a/"app",CONFIG=a/"config",UNIT_DIR=b,UNITS=(name,),
           HOSTING_UNITS=(),FIREWALL_STATUS_UNITS=(),SITE_BACKUP_UNITS=(),SITE_LOG_UNITS=(),
           MONITORS=("vps-control-hosting-worker",),SOURCE=a/"source")
for folder,build in ((panel.APP,"000268"),(panel.SOURCE,"000274")):
    folder.mkdir();(folder/"BUILD").write_text(build)
    (folder/"database").mkdir();(folder/"database/schema.sql").write_text("same schema")
    (folder/"installer/templates").mkdir(parents=True)
    (folder/"installer/templates"/name).write_bytes(old if build=="000268" else old.replace(b"210",b"360"))
panel.CONFIG.mkdir();r.publish_manifest(panel.CONFIG/"release.json",r.record(panel.APP,[unit]))
def stage(source,dest):
    shutil.copytree(source,dest,dirs_exist_ok=True);r.normalize_code_modes(dest)
with patch.object(r,"stage",stage):
    history=r.transition("update",panel)
    assert (history/name).read_bytes()==old and unit.read_bytes()==old.replace(b"210",b"360")
    r.transition("rollback",panel)
    assert r.build(panel.APP)==268 and unit.read_bytes()==old
    panel.activate.side_effect=[RuntimeError("synthetic activation failure"),None]
    try:r.transition("update",panel)
    except RuntimeError as err:assert str(err)=="synthetic activation failure"
    else:raise RuntimeError("failure did not revert")
assert r.build(panel.APP)==268 and unit.read_bytes()==old and (b/"foreign.service").read_text()=="foreign fixture"
assert (unit.stat().st_mode&0o777)==0o644
print("OK real EXDEV mount boundary, exact unit update, rollback and failed activation recovery; foreign unit untouched.",flush=True)
''')
    proc=run("/usr/bin/systemd-run","--wait","--pipe","--collect",
             "--property=ProtectSystem=strict","--property=ReadWritePaths="+str(a)+" "+str(b),
             "--property=NoNewPrivileges=yes","--property=UMask=0077",
             "--property=CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH CAP_FOWNER",
             "/usr/bin/python3","-I","-B",str(script),timeout=45)
    print(proc.stdout,flush=True)

def firewall():
    from site_firewall_inventory import listing
    from site_firewall_plan import TABLE
    unit="vps-control-firewall-status.service"
    timer="vps-control-firewall-status.timer"
    for name in (unit,timer):
        fixed(Path("/etc/systemd/system")/name,(BASE/"installer/templates"/name).read_text())
    require(not listing(run("/usr/sbin/nft","-j","-n","list","tables").stdout),"fixture already has CDNS firewall table")
    run("/usr/bin/systemd-analyze","verify","/etc/systemd/system/"+unit,"/etc/systemd/system/"+timer)
    run("/usr/bin/systemctl","daemon-reload")
    state=Path("/var/lib/vps-control-firewall-status/status.json")
    def observed(expected):
        run("/usr/bin/systemctl","start",unit)
        info=state.lstat();group=pwd.getpwnam("vps-control-agent").pw_gid
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_gid==group and stat.S_IMODE(info.st_mode)==0o640,"status projection ownership")
        value=json.loads(state.read_text());require(value["status"]==expected,"status fixture mismatch")
        # Exact same protocol projection as the agent, under the agent UID.
        probe="import sys;sys.path.insert(0,'/opt/vps-control-panel/agent/src');from server import firewall_info;print(firewall_info()['status'])"
        require(run("/usr/sbin/runuser","-u","vps-control-agent","--","/usr/bin/python3","-I","-B","-c",probe).stdout.strip()==expected,
                "agent status unavailable")
    observed("not-configured")
    # Only an empty table in network-none container. No actual packet rules.
    run("/usr/sbin/nft","create","table","inet","fixture_unrelated")
    try:
        observed("not-configured")
        run("/usr/sbin/nft","create","table","inet",TABLE)
        try:observed("review")
        finally:run("/usr/sbin/nft","delete","table","inet",TABLE)
        observed("not-configured")
        require("fixture_unrelated" in run("/usr/sbin/nft","list","tables").stdout,"unrelated fixture altered")
    finally:run("/usr/sbin/nft","delete","table","inet","fixture_unrelated")
    print("OK real dedicated root firewall status service, agent UID projection, unowned-table refusal and unrelated sentinel preserved.",flush=True)

def sftp_restricted_worker():
    # Dedicated isolated SSH daemon, no actual site or external listener.
    # Reproduce the worker capability bounding set, not unrestricted CI root.
    from site_specs import SiteSpec
    from site_sftp_plan import daemon_config,HOSTKEY
    unit="vps-control-sftp.service"
    conf=Path(HOSTKEY).parent;require(not os.path.lexists(conf),"fixture SFTP occupied")
    conf.mkdir(mode=0o700)
    Path("/run/sshd").mkdir(mode=0o755,exist_ok=True)
    run("/usr/bin/ssh-keygen","-q","-t","ed25519","-N","","-f",HOSTKEY)
    fixed(conf/"sshd_config",daemon_config([SiteSpec("sftpfixture","sftpfixture.test",local=True)]),0o600)
    fixed(Path("/etc/systemd/system")/unit,"""[Unit]
Description=Disposable independent SFTP identity proof
[Service]
Type=simple
UMask=0077
RuntimeDirectory=vps-control-sftp
ExecStart=/usr/sbin/sshd -D -e -f /etc/vps-control-sftp/sshd_config
""")
    run("/usr/bin/systemctl","daemon-reload")
    run("/usr/bin/systemctl","start",unit)
    try:
        deadline=time.monotonic()+10
        while not run("/usr/bin/ss","-H","-ltn","sport = :2222").stdout.strip():
            require(time.monotonic()<deadline,"SFTP fixture listener absent");time.sleep(.2)
        code=("import sys;sys.path.insert(0,'/opt/vps-control-panel/installer/debian');"
              "from site_sftp_systemd import verify_service_identity,assert_idle;"
              "assert verify_service_identity()>1;assert_idle();print('OK restricted SFTP worker kernel cgroup proof')")
        proc=run("/usr/bin/systemd-run","--wait","--pipe","--collect",
                 "--property=CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH CAP_FOWNER CAP_SETUID CAP_SETGID CAP_AUDIT_WRITE",
                 "--property=NoNewPrivileges=yes","/usr/bin/python3","-I","-B","-c",code,timeout=40)
        print(proc.stdout,flush=True)
    finally:run("/usr/bin/systemctl","stop",unit)
    # Only the exact fixture-created service/config and keys, never other paths.
    (Path("/etc/systemd/system")/unit).unlink()
    for path in (conf/"sshd_config",Path(HOSTKEY),Path(HOSTKEY+".pub")):path.unlink()
    conf.rmdir();run("/usr/bin/systemctl","daemon-reload")

def private_site_log():
    # Actual PHP worker as site UID, with display_errors off and private log.
    import grp,urllib.request,urllib.error
    from site_specs import SiteSpec
    from site_hosting_plan import _public_server
    site=SiteSpec("logfixture","logfixture.example.net")
    run("/usr/sbin/useradd","--system","--user-group","--no-create-home","--home-dir","/nonexistent","--shell","/usr/sbin/nologin",site.user)
    account=pwd.getpwnam(site.user);www=grp.getgrnam("www-data").gr_gid
    root=Path(site.root).parent
    # The actual site UID needs traversal before the first log prepare.
    for parent,mode in ((root.parent.parent,0o755),(root.parent,0o711)):
        require(parent.stat().st_uid==0 and parent.stat().st_gid==0,"fixture parents not root")
        parent.chmod(mode)
    root.mkdir(mode=0o750);os.chown(root,account.pw_uid,www)
    for path,gid,mode in ((root/"public",www,0o750),(root/"data",account.pw_gid,0o700)):
        path.mkdir(mode=mode);path.chmod(mode);os.chown(path,account.pw_uid,gid)
    source=root/"public/index.php"
    fixed(source,"<?php trigger_error('CDNS private diagnostic fixture',E_USER_WARNING); echo 'public fixture';",0o640)
    os.chown(source,account.pw_uid,www)
    prepare=("import sys,os;sys.path.insert(0,'/opt/vps-control-panel/installer/debian');"
             "from site_log_scope import prepare_file;"
             "prepare_file('/srv/vps-control/sites/logfixture',os.geteuid(),os.getegid(),'php-error.log')")
    run("/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",prepare)
    log=root/"log/php-error.log";before=log.stat()
    require(before.st_uid==account.pw_uid and before.st_gid==account.pw_gid and stat.S_IMODE(before.st_mode)==0o600,"private PHP log mode")
    # Real timer service operates on one exact synthetic DB+manifest.
    try:panel=pwd.getpwnam("vps-control-panel")
    except KeyError:
        run("/usr/sbin/useradd","--system","--user-group","--no-create-home","--shell","/usr/sbin/nologin","vps-control-panel")
        panel=pwd.getpwnam("vps-control-panel")
    from site_sftp_qa_smoke import create_fixture
    from provision_site_account import manifest_path,write_manifest
    db=Path("/var/lib/vps-control-panel/panel.sqlite3");require(not db.exists(),"fixture inventory occupied")
    db.parent.mkdir(mode=0o700,exist_ok=True);create_fixture(db,[site])
    with sqlite3.connect(db) as con:con.execute("UPDATE sites SET local_only=0,state='active'")
    write_manifest(manifest_path(site.slug),{"slug":site.slug,"domain":site.domain,"status":"active","uid":account.pw_uid,"gid":account.pw_gid})
    name="vps-site-logfixture.conf";pool=Path("/etc/php/8.4/fpm/pool.d")/name;nginx=Path("/etc/nginx/sites-available")/name;link=Path("/etc/nginx/sites-enabled")/name
    fixed(pool,site.fpm_pool(workers=2));fixed(nginx,_public_server(site,["8.8.8.8"]));link.symlink_to(nginx)
    run("/usr/sbin/nginx","-t");run("/usr/sbin/php-fpm8.4","-t")
    for svc in ("php8.4-fpm.service","nginx.service"):run("/usr/bin/systemctl","reload",svc)
    # Actual canonical PHP runtime migration, with synthetic inventory/IPs
    # and only the two real hosting services instead of a deployed panel.
    from unittest.mock import patch
    import activate_hosting_site as hosting
    from site_publication_inventory import load
    from site_hosting_plan import plan as hosting_plan
    from site_removal_public import expected_dns
    from site_hosting_transaction import journal,digest
    from site_log_migration_runtime import enable,recover_all,resize
    from site_log_migration import ROOT,row_for
    from site_backup_active_maintenance import replace_exact
    target,_,occupied=load(site.slug);ips={"8.8.8.8"}
    candidate=hosting_plan(site,list(target.names),ips,expected_dns(target,ips),occupied,workers=2)
    http={"slug":site.slug,"domains":candidate["domains"],"status":"active","enabled":"etc/nginx/sites-enabled/"+name,
          "files":{key:digest(body.encode("ascii")) for key,body in candidate["files"].items()}}
    hosting.STATE.mkdir(mode=0o700,exist_ok=True)
    journal(hosting.STATE/(site.slug+".json"),http,initial=True)
    ROOT.mkdir(mode=0o700);folder=ROOT/site.slug;folder.mkdir(mode=0o700)
    fixed(folder/"old-pool.conf",site.fpm_pool(workers=2),0o600)
    journal(folder/"transaction.json",row_for(site,target.fingerprint,2,http,"preparing"),initial=True)
    replace_exact(pool,site.fpm_pool(workers=2).encode("ascii"),site.fpm_pool(workers=2,private_logs=True).encode("ascii"))
    with patch.object(hosting,"read_ips",lambda:ips),patch.object(hosting,"UNITS",("nginx.service","php8.4-fpm.service")):
        require(recover_all() and pool.read_bytes()==site.fpm_pool(workers=2).encode("ascii"),"interrupted migration rollback failed")
        require(enable(site.slug,target.fingerprint),"existing PHP migration failed")
        require(enable(site.slug,target.fingerprint),"existing PHP migration not idempotent")
        old_nginx=nginx.read_bytes();old_link=link.lstat().st_ino;old_content=source.read_bytes()
        require(resize(site.slug,target.fingerprint,1),"PHP Lite profile refused")
        require(pool.read_bytes()==site.fpm_pool(workers=1,private_logs=True).encode("ascii")
                and nginx.read_bytes()==old_nginx and link.lstat().st_ino==old_link
                and source.read_bytes()==old_content and resize(site.slug,target.fingerprint,1),
                "profile changed unrelated material or private logging")
        from hosting_runtime import CapacityError
        with patch.object(hosting,"hosting_capacity_budget",return_value=(1,[],0)),patch("hosting_runtime.available_memory",return_value=0):
            try:resize(site.slug,target.fingerprint,2)
            except CapacityError:pass
            else:raise RuntimeError("profile increase without capacity accepted")
        require(pool.read_bytes()==site.fpm_pool(workers=1,private_logs=True).encode("ascii"),
                "refused increase changed pool")
        require(not __import__("site_log_migration").pending(),"profile recovery still pending")
        print("OK real PHP two-to-one profile, original log mode, Nginx link and site content preserved.",flush=True)

    print("OK real PHP log migration recovered interrupted pool then activated canonical private template.",flush=True)
    req=urllib.request.Request("http://127.0.0.1/",headers={"Host":site.domain})
    deadline=time.monotonic()+15
    while True:
        try:
            with urllib.request.urlopen(req,timeout=3) as r:
                body=r.read(256)
                if body==b"public fixture":break
        except urllib.error.HTTPError as e:
            require(e.code in (404,502,503),"unexpected fixture HTTP error")
        require(time.monotonic()<deadline,"logged PHP site did not converge");time.sleep(.25)
    tail=("import sys,os;sys.path.insert(0,'/opt/vps-control-panel/installer/debian');"
          "from site_log_scope import tail;"
          "assert b'CDNS private diagnostic fixture' in tail('/srv/vps-control/sites/logfixture',os.geteuid(),os.getegid(),'php-error.log')")
    deadline=time.monotonic()+15
    while run("/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",tail,success=None).returncode!=0:
        require(time.monotonic()<deadline,"PHP private error not written")
        with urllib.request.urlopen(req,timeout=3) as r:require(r.read(256)==b"public fixture","PHP response changed")
        time.sleep(.25)
    after=log.stat();require((after.st_uid,after.st_gid,stat.S_IMODE(after.st_mode))==(account.pw_uid,account.pw_gid,0o600),"PHP log owner/mode changed")
    try:urllib.request.urlopen(urllib.request.Request("http://127.0.0.1/log/php-error.log",headers={"Host":site.domain}),timeout=3)
    except urllib.error.HTTPError as e:require(e.code==404,"private log HTTP response changed")
    else:raise RuntimeError("private log publicly exposed")
    print("OK real PHP private error log as site UID, display_errors off and HTTP access denied.",flush=True)
    append="with open('/srv/vps-control/sites/logfixture/log/php-error.log','ab') as f:f.write(b'x'*2097152+b'\\nlast fixture error\\n')"
    run("/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",append)
    for unit in ("vps-control-site-log-worker.service","vps-control-site-log-worker.timer"):
        fixed(Path("/etc/systemd/system")/unit,(BASE/"installer/templates"/unit).read_text())
    run("/usr/bin/systemd-analyze","verify","/etc/systemd/system/vps-control-site-log-worker.service","/etc/systemd/system/vps-control-site-log-worker.timer")
    run("/usr/bin/systemctl","daemon-reload")
    run("/usr/bin/systemctl","start","vps-control-site-log-worker.service",timeout=130)
    proof=log.stat();require(proof.st_size<524288 and proof.st_uid==account.pw_uid and stat.S_IMODE(proof.st_mode)==0o600,
                              "real rotation did not preserve owner or bound")
    check=("import sys,os;sys.path.insert(0,'/opt/vps-control-panel/installer/debian');"
           "from site_log_scope import tail;"
           "assert b'last fixture error' in tail('/srv/vps-control/sites/logfixture',os.geteuid(),os.getegid(),'php-error.log')")
    run("/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",check)
    print("OK real restricted log retention service, recent PHP diagnostic preserved.",flush=True)

    # Actual systemd-journal identity fields, bounded query and delegated
    # site-UID writer. This proves the projection boundary independently
    # from the Python runtime manifest verification exercised by unit tests.
    from site_python_log_projection import bounded_read,render,MAX_ROWS
    marker="CDNS python private fixture"
    unit="vps-python-"+site.slug+".service"
    foreign="vps-python-foreign-logfixture.service"
    for name,message in ((unit,marker),(foreign,"foreign diagnostic must not appear")):
        path=Path("/etc/systemd/system")/name
        fixed(path,"[Service]\nType=oneshot\nUser="+site.user+"\nGroup="+site.user+
              "\nStandardOutput=journal\nStandardError=journal\nExecStart=/usr/bin/python3 -I -B -c \"import sys; print('"+message+"', file=sys.stderr)\"\n")
        run("/usr/bin/systemd-analyze","verify",str(path))
    run("/usr/bin/systemctl","daemon-reload")
    for name in (unit,foreign):run("/usr/bin/systemctl","start",name)
    args=["/usr/bin/journalctl","--no-pager","--quiet","--output=json",
          "--output-fields=MESSAGE,_SYSTEMD_UNIT,_UID,__REALTIME_TIMESTAMP",
          "-n",str(MAX_ROWS),"_SYSTEMD_UNIT="+unit,"_UID="+str(account.pw_uid)]
    deadline=time.monotonic()+15
    while True:
        content=render(bounded_read(args),site,account.pw_uid)
        if marker.encode() in content:break
        require(time.monotonic()<deadline,"Python journal identity not visible");time.sleep(.25)
    require(b"foreign diagnostic" not in content,"another site's journal crossed boundary")
    writer=("import sys,os;sys.path.insert(0,'/opt/vps-control-panel/installer/debian');"
            "from site_log_scope import replace_projection;"
            "replace_projection('/srv/vps-control/sites/logfixture',os.geteuid(),os.getegid(),'python-error.log',sys.stdin.buffer.read(524289))")
    subprocess.run(["/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",writer],
                   input=content,check=True,timeout=5)
    info=(root/"log/python-error.log").stat()
    require((info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(account.pw_uid,account.pw_gid,0o600),
            "Python private log owner/mode invalid")
    check=("import sys,os;sys.path.insert(0,'/opt/vps-control-panel/installer/debian');"
           "from site_log_scope import tail;"
           "assert b'CDNS python private fixture' in tail('/srv/vps-control/sites/logfixture',os.geteuid(),os.getegid(),'python-error.log')")
    run("/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",check)
    print("OK actual bounded systemd journal query and private Python log projection; foreign unit excluded.",flush=True)


def sftp_recovery():
    fixed(APP/"tests/site_sftp_recovery_smoke.py",(BASE/"tests/integration/site_sftp_recovery_smoke.py").read_text())
    run("/usr/bin/env","VPS_CONTROL_CI_DISPOSABLE=1","/usr/bin/python3","-I","-B",
        str(APP/"tests/site_sftp_recovery_smoke.py"),"stage",timeout=70)
    # The original daemon can survive manager reloads performed during
    # panel updates. The restricted worker must prove the same PID even
    # when systemd resets only its ExecStart execution metadata.
    from site_sftp_systemd import property_value
    before=property_value("MainPID");require(before.isdigit() and int(before)>1,"fixture daemon absent")
    run("/usr/bin/systemctl","daemon-reload")
    require(property_value("MainPID")==property_value("ExecMainPID")==before,"daemon PID changed across reload")
    print("OK real active SFTP survives daemon-reload; manager PID proof retained.",flush=True)
    proc=run("/usr/bin/systemd-run","--wait","--pipe","--collect","--setenv=VPS_CONTROL_CI_DISPOSABLE=1",
             "--property=CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH CAP_FOWNER CAP_SETUID CAP_SETGID CAP_AUDIT_WRITE",
             "--property=NoNewPrivileges=yes","/usr/bin/python3","-I","-B",
             str(APP/"tests/site_sftp_recovery_smoke.py"),"recover",timeout=90)
    print(proc.stdout,flush=True)

def sftp_alias_lifecycle():
    script=APP/"tests/site_sftp_alias_lifecycle_smoke.py"
    fixed(script,(BASE/"tests/integration/site_sftp_alias_lifecycle_smoke.py").read_text())
    run("/usr/bin/env","VPS_CONTROL_CI_DISPOSABLE=1","/usr/bin/python3","-I","-B",str(script),"setup",timeout=60)
    proof=run("/usr/bin/systemd-run","--unit=cdns-sftp-worker-uid-proof.service","--wait","--pipe","--collect",
               "--setenv=VPS_CONTROL_CI_DISPOSABLE=1","--property=Group=vps-control-agent",
               "--property=CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH CAP_FOWNER CAP_SETUID CAP_SETGID CAP_AUDIT_WRITE",
               "--property=NoNewPrivileges=yes","--property=PrivateTmp=yes","--property=PrivateDevices=yes","--property=ProtectHome=yes",
               "--property=ProtectSystem=strict","--property=UMask=0077",
               "--property=ReadWritePaths=/etc/vps-control-sftp /etc/systemd/system /srv/vps-control /var/lib/vps-control-sftp /var/lib/vps-control-agent-jobs /var/lib/vps-control-sites/.lock /run/lock",
               "--property=RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK",
               "/usr/bin/python3","-I","-B",str(script),"uidproof",timeout=30,success=True)
    print(proof.stdout,flush=True)
    # Lifecycle fixture must observe newly-created host bind mounts. The separate
    # UID probe above matches the complete production sandbox without mutating mounts.
    result=run("/usr/bin/systemd-run","--unit=vps-control-sftp-worker.service","--wait","--pipe","--collect",
               "--setenv=VPS_CONTROL_CI_DISPOSABLE=1","--property=Group=vps-control-agent",
               "--property=CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH CAP_FOWNER CAP_SETUID CAP_SETGID CAP_AUDIT_WRITE",
               "--property=NoNewPrivileges=yes","/usr/bin/python3","-I","-B",str(script),"exercise",timeout=300,success=None)
    print(result.stdout[-3000:],flush=True)
    if result.returncode:
        # Only synthetic unit logs, no plaintext or hashes in commands/errors.
        print(result.stderr[-8500:],file=sys.stderr,flush=True)
        print(run("/usr/bin/journalctl","--no-pager","-u","vps-control-sftp.service","-n","50","-o","cat",success=None).stdout[-8500:],file=sys.stderr,flush=True)
        raise RuntimeError("fixture do coordenador SFTP recusada")
    run("/usr/bin/env","VPS_CONTROL_CI_DISPOSABLE=1","/usr/bin/python3","-I","-B",str(script),"cleanup",timeout=30)

def certbot_renewal_mode():
    # Real Debian ConfigObj parser, native Certbot locks and root-only
    # copies using exclusively isolated synthetic files; never real sites.
    from site_removal_renewal import verify_renewal,disable_renewal,read_renewal,certbot_locks
    from site_hosting_transaction import TransactionError
    base=Path("/var/lib/cdns-renewal-fixture")
    require(not os.path.lexists(base),"fixture renewal exists")
    base.mkdir(mode=0o700);source=base/"renewal";source.mkdir(mode=0o700)
    backup=base/"history";backup.mkdir(mode=0o700)
    name="vps-control-renewalfixture";live="/etc/letsencrypt/live/"+name
    webroot="/var/lib/vps-control-acme/challenges/renewalfixture"
    candidate={"slug":"renewalfixture","domains":["renewalfixture.example.net"],"lineage":live,"webroot":webroot}
    body=(f"version = 4.0.0\narchive_dir = /etc/letsencrypt/archive/{name}\n"
          + "".join(f"{k} = {live}/{k}.pem\n" for k in ("cert","chain","fullchain","privkey"))
          + f"[renewalparams]\nauthenticator = webroot\nwebroot_path = {webroot},\n"
          + f"[[webroot_map]]\nrenewalfixture.example.net = {webroot}\n")
    target=source/(name+".conf");fixed(target,body,0o644)
    foreign=source/"foreign.conf";fixed(foreign,"untouched",0o644)
    for path in ("/etc/letsencrypt","/var/lib/letsencrypt","/var/log/letsencrypt"):
        Path(path).mkdir(mode=0o700,parents=True,exist_ok=True)
    with certbot_locks():
        require(verify_renewal(candidate,renewal_dir=source)[1]==body.encode(),"canonical Certbot source rejected")
        try:read_renewal(target)
        except TransactionError:pass
        else:raise RuntimeError("private copy accepted public mode")
        target.chmod(0o666)
        try:verify_renewal(candidate,renewal_dir=source)
        except TransactionError:pass
        else:raise RuntimeError("writable Certbot source accepted")
        target.chmod(0o644)
        require(disable_renewal(candidate,backup,renewal_dir=source)=="disabled","renewal not disabled")
    saved=backup/"renewal.conf"
    require(not target.exists() and saved.read_bytes()==body.encode() and stat.S_IMODE(saved.stat().st_mode)==0o600
            and foreign.read_text()=="untouched","exact private renewal backup or foreign source failed")
    print("OK real Certbot 0644 canonical source retired, 0600 private exact copy, writable/foreign sources protected.",flush=True)

def maria():
    from site_mariadb_contract import SERVICE,CONFIG,DROP_IN,host_config,service_drop_in,tenant_queries,verify_tenant
    from site_mariadb_runtime import verified_host,_rows,UNIT_PROPERTIES
    from site_optional_database_inventory import STOCK,unit
    from site_optional_database_plan import MariaDBPlan,MARIADB_SOCKET
    from site_mariadb_tenant_maintenance import ddl
    from site_specs import SiteSpec
    for name in STOCK:
        row=unit(name);require(row["ActiveState"]=="inactive" and row["LoadState"] in ("not-found","masked"),"stock DB service active/unmasked")
    a=MariaDBPlan(SiteSpec("systemda","systemda.example.net"));b=MariaDBPlan(SiteSpec("systemdb","systemdb.example.net"))
    for plan in (a,b):
        run("/usr/sbin/useradd","--system","--no-create-home","--shell","/usr/sbin/nologin",plan.user)
    fixed(Path(CONFIG),host_config(a));fixed(Path(DROP_IN),service_drop_in())
    run("/usr/bin/systemd-analyze","verify",DROP_IN);run("/usr/bin/systemctl","daemon-reload")
    run("/usr/bin/systemctl","enable",SERVICE)
    try:
        run("/usr/bin/systemctl","start",SERVICE)
        deadline=time.monotonic()+30;last_reason="not ready"
        while time.monotonic()<deadline:
            try:
                if verified_host():break
            except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as error:last_reason=type(error).__name__+": "+str(error)[:160]
            time.sleep(.5)
        else:
            # Synthetic fixture only: display requested property names and
            # presence; no environment contents or other private values.
            probe=run("/usr/bin/systemctl","show","--all",*[f"--property={p}" for p in UNIT_PROPERTIES],SERVICE)
            props=dict(line.split("=",1) for line in probe.stdout.splitlines() if "=" in line)
            print("Fixture systemd property presence:",json.dumps({k:("empty" if not props[k] else "present") if k in props else "missing" for k in UNIT_PROPERTIES}),flush=True)
            print("Fixture unit fields:",json.dumps({k:props.get(k) for k in ("LoadState","ActiveState","UnitFileState","FragmentPath","MemoryMax","TasksMax","RestrictAddressFamilies","Names","User","Group","MainPID","ExecStart")}),flush=True)
            for name in ("mariadb.pid","mariadb.sock"):
                path=Path("/run/vps-control-mariadb")/name
                try:
                    info=path.lstat()
                    print("Fixture runtime metadata:",name,oct(stat.S_IMODE(info.st_mode)),info.st_uid,info.st_gid,info.st_nlink,info.st_size,flush=True)
                except FileNotFoundError:print("Fixture runtime metadata:",name,"missing",flush=True)
            raise RuntimeError("dedicated MariaDB systemd proof failed: "+last_reason)
        for plan in (a,b):
            for step in range(3):require(ddl(plan,step),"fixture DDL unproved")
            require(verify_tenant(plan,[_rows(query) for query in tenant_queries(plan)]),"tenant grant proof failed")
            base=["/usr/sbin/runuser","-u",plan.user,"--","/usr/bin/mariadb","--no-defaults","--protocol=socket","--socket="+MARIADB_SOCKET,"--user="+plan.user,"--batch","--skip-column-names"]
            run(*base,"--database="+plan.database,"--execute=SELECT 1;")
            other=b if plan==a else a
            run(*base,"--database="+other.database,"--execute=SELECT 1;",success=False)
        require(verified_host(),"dedicated host proof changed")
        print("OK real systemd MariaDB exact dedicated unit, effective options/socket, two Unix-authenticated tenants, cross-access denied, no public listener.",flush=True)
    finally:
        # Disposable container only. Preserve fixture data until container exits.
        run("/usr/bin/systemctl","stop",SERVICE,timeout=70)

def backup_cgroup():
    unit="vps-control-site-backup-worker.service"
    stage=Path("/run/vps-control-site-backup")
    require(not os.path.lexists(stage),"fixture staging path already exists")
    fixed(APP/"tests/site_backup_cgroup_smoke.py",(BASE/"tests/integration/site_backup_cgroup_smoke.py").read_text())
    fixed(Path("/etc/systemd/system")/unit,(BASE/"tests/integration/vps-control-site-backup-worker.fixture.service").read_text())
    run("/usr/bin/systemd-analyze","verify","/etc/systemd/system/"+unit)
    run("/usr/bin/systemctl","daemon-reload")
    try:run("/usr/bin/systemctl","start",unit,timeout=60)
    finally:
        # The unit only handles synthetic fixtures; journal contains fixed proofs.
        print(run("/usr/bin/journalctl","--no-pager","-n","30","-u",unit,timeout=10,success=None).stdout,flush=True)
    require(not any(line.split()[4]==str(stage) or line.split()[4].startswith(str(stage)+"/")
                    for line in Path("/proc/self/mountinfo").read_text().splitlines()),"private stage mount leaked into parent namespace")
    if os.path.lexists(stage):
        info=stage.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022
                and not any(stage.iterdir()),"unexpected parent staging contents")
    print("OK backup fixture namespace removed after service exits; no actual site backup or change to host swap.",flush=True)

def backup_transaction():
    # Reuse the exact dedicated unit name, now with the actual reserved-site
    # operation and narrow CAP_KILL for cross-UID cancellation. Only this
    # network-none disposable fixture is affected.
    unit="vps-control-site-backup-worker.service"
    from site_specs import SiteSpec
    from site_backup_keyring import CIPHER
    spec=SiteSpec("backupfixture","backupfixture.test",local=True)
    for user in (spec.user,CIPHER):
        run("/usr/sbin/useradd","--system","--user-group","--no-create-home","--shell","/usr/sbin/nologin",user)
    site=pwd.getpwnam(spec.user)
    source=Path(spec.root).parent
    require(not os.path.lexists(source),"fixture site occupied")
    source.mkdir(parents=True,mode=0o700)
    for p in (source,source/"public",source/"data"):
        if p!=source:p.mkdir(mode=0o700)
        os.chown(p,site.pw_uid,site.pw_gid);p.chmod(0o700)
    payload=source/"public/index.php";payload.write_text("synthetic reserved-site backup")
    db=source/"data/fixture.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE fixture(x INTEGER)");conn.execute("INSERT INTO fixture VALUES(42)")
    for p in (payload,db):
        os.chown(p,site.pw_uid,site.pw_gid);p.chmod(0o600)
    root=Path("/var/lib/cdns-backup-fixture")
    for p in (root,root/"keys",root/"store",root/"store/jobs",root/"store/archives"):p.mkdir(mode=0o700)
    for name in ("src/bin/site-backup-cipher.php","src/app/SiteBackupCipher.php","tests/integration/site_backup_systemd_transaction_smoke.py"):
        dest=APP/name if not name.startswith("tests/") else APP/"tests/site_backup_systemd_transaction_smoke.py"
        fixed(dest,(BASE/name).read_text())
    old=(BASE/"tests/integration/vps-control-site-backup-worker.fixture.service").read_text()
    path=Path("/etc/systemd/system")/unit
    require(path.read_text()==old,"synthetic fixture unit changed")
    next_unit=old.replace("site_backup_cgroup_smoke.py","site_backup_systemd_transaction_smoke.py").replace("TimeoutStartSec=45","TimeoutStartSec=210").replace("CAP_DAC_OVERRIDE","CAP_DAC_OVERRIDE CAP_KILL")
    next_unit+="ReadWritePaths=/var/lib/cdns-backup-fixture\n"
    path.write_text(next_unit);run("/usr/bin/systemd-analyze","verify",str(path));run("/usr/bin/systemctl","daemon-reload")
    try:run("/usr/bin/systemctl","start",unit,timeout=205)
    finally:print(run("/usr/bin/journalctl","--no-pager","-n","45","-u",unit,timeout=10,success=None).stdout,flush=True)
    require(not any(line.split()[4]=="/run/vps-control-site-backup" for line in Path("/proc/self/mountinfo").read_text().splitlines()),
            "private backup mount escaped")
    print("OK dedicated journaled synthetic site backup and restored candidate; no live or provider mutation.",flush=True)

def backup_restore_scope():
    # Synthetic backup fixture only. Parent is the existing backup sandbox;
    # child runs actual runtime under exact fixed transient properties.
    import grp
    root=Path("/srv/vps-control/sites/backupfixture")
    other=root.parent/"restore-other"/"sentinel"
    fixed(other,"not selected")
    original=root/"public/index.php";original.write_text("synthetic changed before restore")
    site=pwd.getpwnam("vps-site-backupfixture")
    for path in (root,root/"public"):
        os.chown(path,site.pw_uid,grp.getgrnam("www-data").gr_gid);path.chmod(0o750)
    storage=Path("/var/lib/cdns-backup-fixture")
    (storage/"queue").mkdir(mode=0o700)
    for name in ("hosting_dispatch.py","hosting_request_receipt.py"):
        target=APP/"agent/src"/name
        if not target.exists():fixed(target,(BASE/"agent/src"/name).read_text())
    for name in ("site_backup_systemd_restore_dispatch_smoke.py","site_backup_systemd_restore_runtime_smoke.py"):
        fixed(APP/"tests"/name,(BASE/"tests/integration"/name).read_text())
    parent="vps-control-site-backup-worker.service";unit="vps-control-site-restore-worker.service"
    path=Path("/etc/systemd/system")/parent
    old=path.read_text()
    path.write_text(old.replace("site_backup_systemd_transaction_smoke.py","site_backup_systemd_restore_dispatch_smoke.py").replace("TimeoutStartSec=210","TimeoutStartSec=420"))
    run("/usr/bin/systemd-analyze","verify",str(path));run("/usr/bin/systemctl","daemon-reload")
    try:run("/usr/bin/systemctl","start",parent,timeout=415)
    finally:
        for name in (parent,unit):print(run("/usr/bin/journalctl","--no-pager","-n","50","-u",name,timeout=10,success=None).stdout,flush=True)
    require(other.read_text()=="not selected" and original.read_text()=="synthetic reserved-site backup","scoped restore not proved by parent")
    require(not any(line.split()[4]=="/run/vps-control-site-backup" for line in Path("/proc/self/mountinfo").read_text().splitlines()),"restore staging escaped")
    print("OK disposable actual root restore dispatch from backup service.",flush=True)

def active_backup():
    # Dedicated disposable Nginx/PHP site; never run on an installed VPS.
    require(Path("/proc/sys/net/ipv4/ip_unprivileged_port_start").read_text().strip()=="1024",
            "privileged-port threshold must match Debian VPS")
    import grp
    from site_specs import SiteSpec
    from site_hosting_plan import _public_server
    from site_backup_keyring import Keyring
    spec=SiteSpec("activefixture","activefixture.example.net")
    run("/usr/sbin/useradd","--system","--user-group","--no-create-home","--shell","/usr/sbin/nologin",spec.user)
    account=pwd.getpwnam(spec.user);www=grp.getgrnam("www-data").gr_gid
    root=Path(spec.root).parent;root.mkdir(mode=0o750);os.chown(root,account.pw_uid,www)
    for p,g,m in ((root/"public",www,0o750),(root/"data",account.pw_gid,0o700),(root/"log",account.pw_gid,0o700)):
        p.mkdir(mode=m);p.chmod(m);os.chown(p,account.pw_uid,g)
    index=root/"public/index.php";fixed(index,"<?php echo 'active fixture';",0o640);os.chown(index,account.pw_uid,www)
    db=root/"data/demo.sqlite3"
    # Independent backup fixture uses the same synthetic application marker.
    # A clean close/checkpoint is mandatory: active backup rejects leftover
    # SQLite sidecars instead of silently losing committed WAL transactions.
    code="""import os,sqlite3,sys
from pathlib import Path
root=Path(sys.argv[1]);os.umask(0o077)
db=sqlite3.connect(root/'data/demo.sqlite3')
db.execute('CREATE TABLE fixture(x INTEGER)');db.execute('INSERT INTO fixture VALUES(11)');db.commit()
assert db.execute('PRAGMA journal_mode=WAL').fetchone()==('wal',)
db.execute('PRAGMA wal_autocheckpoint=0')
db.execute('CREATE TABLE application_marker(text)')
db.execute('INSERT INTO application_marker VALUES (?)',('cdns committed WAL application row',));db.commit()
assert db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]==0
assert db.execute('PRAGMA journal_mode=DELETE').fetchone()==('delete',)
db.close()
for suffix in ('db','sqlite'):
 extra=sqlite3.connect(root/('data/application.'+suffix))
 extra.execute('CREATE TABLE application_marker(text)')
 extra.execute('INSERT INTO application_marker VALUES (?)',('synthetic '+suffix,));extra.commit();extra.close()
(root/'data/legacy.db').write_bytes(b'ordinary non-SQLite fixture')
(root/'log/application.log').write_text('synthetic log\\n')
"""
    subprocess.run(["/usr/bin/python3","-I","-B","-c",code,str(root)],check=True,timeout=10,
                   user=account.pw_uid,group=account.pw_gid,extra_groups=[],env=ENV)
    require(not any(db.with_name(db.name+s).exists() for s in ("-wal","-shm","-journal")),"backup fixture SQLite ainda possui sidecar")
    name="vps-site-activefixture.conf"
    nginx=Path("/etc/nginx/sites-available")/name;fixed(nginx,_public_server(spec,["8.8.8.8"]))
    fixed(Path("/etc/php/8.4/fpm/pool.d")/name,spec.fpm_pool(workers=1))
    (Path("/etc/nginx/sites-enabled")/name).symlink_to(nginx)
    storage=Path("/var/lib/cdns-active-fixture")
    for p in (storage,storage/"store",storage/"store/jobs",storage/"store/archives",storage/"keys",storage/"queue"):
        p.mkdir(mode=0o700)
    ident={"slug":spec.slug,"domain":spec.domain,"site_id":2,"created_at":2,"uid":account.pw_uid,"runtime":"php"}
    Keyring(storage/"keys",0).create(ident,confirmed=True)
    for path in ("/etc/letsencrypt","/var/lib/letsencrypt","/var/log/letsencrypt"):
        Path(path).mkdir(mode=0o700,parents=True,exist_ok=True)
    # Root-only actual account lock for parent recovery; fixture inventory
    # itself remains synthetic and never touches the user environment.
    state=Path("/var/lib/vps-control-sites");state.mkdir(mode=0o700,exist_ok=True)
    (state/".lock").touch(mode=0o600,exist_ok=True)
    for name in ("hosting_worker.py","site_data_worker.py","active_backup_dispatch.py"):
        target=APP/"agent/src"/name
        if not target.exists():fixed(target,(BASE/"agent/src"/name).read_text())
    for name in ("site_backup_systemd_active_dispatch_smoke.py","site_backup_systemd_active_runtime_smoke.py","site_backup_review_systemd_smoke.py"):
        fixed(APP/"tests"/name,(BASE/"tests/integration"/name).read_text())
    run("/usr/sbin/nginx","-t");run("/usr/sbin/php-fpm8.4","-t")
    run("/usr/bin/systemctl","start","php8.4-fpm.service","nginx.service",timeout=30)
    for svc in ("php8.4-fpm.service","nginx.service"):run("/usr/bin/systemctl","reload",svc,timeout=30)
    parent="vps-control-hosting-worker.service";child="vps-control-site-active-backup-worker.service"
    unit=Path("/etc/systemd/system")/parent
    fixed(unit,"""[Unit]
Description=Disposable hosting parent for active backup proof
[Service]
Type=oneshot
User=root
Group=vps-control-agent
TimeoutStartSec=360
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectHome=yes
ProtectSystem=strict
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
ReadWritePaths=/etc/letsencrypt /var/lib/letsencrypt /var/log/letsencrypt /var/lib/cdns-active-fixture /run/lock /var/lib/vps-control-sites/.lock /etc/nginx/sites-available /etc/php/8.4/fpm/pool.d -/var/log/php8.4-fpm.log -/run/nginx.pid -/var/log/nginx/access.log -/var/log/nginx/error.log
CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH CAP_FOWNER CAP_SETUID CAP_SETGID CAP_AUDIT_WRITE CAP_NET_BIND_SERVICE
AmbientCapabilities=CAP_SETUID
ExecStart=/usr/bin/python3 -I -B /opt/vps-control-panel/tests/site_backup_systemd_active_dispatch_smoke.py
Environment=VPS_CONTROL_CI_DISPOSABLE=1
""")
    run("/usr/bin/systemd-analyze","verify",str(unit));run("/usr/bin/systemctl","daemon-reload")
    try:run("/usr/bin/systemctl","start",parent,timeout=345)
    finally:
        for svc in (parent,child):print(run("/usr/bin/journalctl","--no-pager","-n","50","-u",svc,timeout=10,success=None).stdout,flush=True)
    require(nginx.read_text()==_public_server(spec,["8.8.8.8"]) and (root/"public/index.php").read_text()=="<?php echo 'active fixture';",
            "active publication or site files altered")
    print("OK disposable PHP active-site backup and native Certbot handoff.",flush=True)

def active_restore_archive():
    # Synthetic pre-restoration edit; the archive from the prior active
    # backup is real, encrypted, and belongs to this fixture's site.
    root=Path("/srv/vps-control/sites/activefixture")
    index=root/"public/index.php";index.write_text("<?php echo 'changed after backup';")
    log=root/"log/application.log";log_inode=log.stat().st_ino
    account=pwd.getpwnam("vps-site-activefixture")
    code="""import sqlite3,sys
from pathlib import Path
root=Path(sys.argv[1])
db=sqlite3.connect(root/'data/demo.sqlite3')
db.execute('UPDATE fixture SET x=77')
db.execute('UPDATE application_marker SET text=?',('changed after backup',));db.commit();db.close()
for suffix in ('db','sqlite'):
 extra=sqlite3.connect(root/('data/application.'+suffix))
 extra.execute('UPDATE application_marker SET text=?',('changed after backup',));extra.commit();extra.close()
(root/'data/legacy.db').write_bytes(b'changed ordinary file')
with (root/'log/application.log').open('a') as f:f.write('after backup\\n')
"""
    subprocess.run(["/usr/bin/python3","-I","-B","-c",code,str(root)],check=True,timeout=10,
                   user=account.pw_uid,group=account.pw_gid,extra_groups=[],env=ENV)
    for name in ("site_backup_systemd_active_restore_runtime_smoke.py","site_backup_systemd_active_restore_dispatch_smoke.py"):
        fixed(APP/"tests"/name,(BASE/"tests/integration"/name).read_text())
    parent="vps-control-hosting-worker.service";child="vps-control-site-active-restore-worker.service"
    path=Path("/etc/systemd/system")/parent;old=path.read_text()
    require("site_backup_systemd_active_dispatch_smoke.py" in old,"parent sintético divergente")
    path.write_text(old.replace("site_backup_systemd_active_dispatch_smoke.py","site_backup_systemd_active_restore_dispatch_smoke.py"))
    run("/usr/bin/systemd-analyze","verify",str(path));run("/usr/bin/systemctl","daemon-reload")
    try:run("/usr/bin/systemctl","start",parent,timeout=345)
    finally:
        for svc in (parent,child):print(run("/usr/bin/journalctl","--no-pager","-n","60","-u",svc,timeout=10,success=None).stdout,flush=True)
        path.write_text(old);run("/usr/bin/systemctl","daemon-reload")
    require(index.read_text()=="<?php echo 'active fixture';","arquivo autenticado não restaurado")
    code="""import sqlite3,sys
from pathlib import Path
root=Path(sys.argv[1])
db=sqlite3.connect('file:'+str(root/'data/demo.sqlite3')+'?mode=ro',uri=True)
assert db.execute('SELECT x FROM fixture').fetchone()==(11,)
assert db.execute('SELECT text FROM application_marker').fetchone()==('cdns committed WAL application row',)
db.close()
for suffix in ('db','sqlite'):
 extra=sqlite3.connect('file:'+str(root/('data/application.'+suffix))+'?mode=ro',uri=True)
 assert extra.execute('SELECT text FROM application_marker').fetchone()==('synthetic '+suffix,)
 extra.close()
assert (root/'data/legacy.db').read_bytes()==b'ordinary non-SQLite fixture'
assert (root/'log/application.log').read_text()=='synthetic log\\nafter backup\\n'
"""
    subprocess.run(["/usr/bin/python3","-I","-B","-c",code,str(root)],check=True,timeout=10,
                   user=account.pw_uid,group=account.pw_gid,extra_groups=[],env=ENV)
    require(log.stat().st_ino==log_inode,"log ativo substituído na restauração")
    print("OK active archive restored original PHP and SQLite content.",flush=True)
    print("OK authenticated site archive restored the checkpointed application row; live diagnostic log preserved outside restore.",flush=True)
    print("OK compatible-pair encrypted active backup and restoration: .sqlite3/.sqlite/.db and ordinary legacy .db verified by site UID.",flush=True)

def active_restore_scope():
    # Reuse the already exercised synthetic active PHP site. The child is
    # restricted to its selected tree + managed publication configuration.
    for name in ("site_backup_active_restore_scope_smoke.py","site_backup_active_restore_scope_dispatch_smoke.py"):
        fixed(APP/"tests"/name,(BASE/"tests/integration"/name).read_text())
    parent="vps-control-hosting-worker.service";child="vps-control-site-active-restore-worker.service"
    path=Path("/etc/systemd/system")/parent;old=path.read_text()
    require("site_backup_systemd_active_dispatch_smoke.py" in old,"parent sintético divergente")
    path.write_text(old.replace("site_backup_systemd_active_dispatch_smoke.py","site_backup_active_restore_scope_dispatch_smoke.py"))
    run("/usr/bin/systemd-analyze","verify",str(path));run("/usr/bin/systemctl","daemon-reload")
    try:run("/usr/bin/systemctl","start",parent,timeout=345)
    finally:
        for svc in (parent,child):print(run("/usr/bin/journalctl","--no-pager","-n","45","-u",svc,timeout=10,success=None).stdout,flush=True)
        path.write_text(old);run("/usr/bin/systemctl","daemon-reload")
    root=Path("/srv/vps-control/sites/activefixture")
    require((root/"public/index.php").read_text()=="<?php echo 'restored fixture';","escopo restaurado não comprovado")
    print("OK actual active restore scope fixture with prior publication and original scopes retained.",flush=True)

def backup_queue():
    # Exact production worker unit in the disposable network-none container.
    # Actual queue/result ownership, private mount, lock, receipt and retirement.
    # No real panel manifest exists, so plan must fail safely; interrupted
    # apply marker must become review without replay. No user data.
    unit="vps-control-site-backup-worker.service"
    agent=pwd.getpwnam("vps-control-agent")
    if not (APP/"BUILD").exists():fixed(APP/"BUILD",(BASE/"BUILD").read_text())
    for name in ("server.py","site_backup_worker.py","site_data_worker.py","hosting_dispatch.py","hosting_request_receipt.py"):
        target=APP/"agent/src"/name
        if not target.exists():fixed(target,(BASE/"agent/src"/name).read_text())
    queue=Path("/var/lib/vps-control-agent-jobs")
    state=Path("/var/lib/vps-control-hosting-worker")
    retired=Path("/var/lib/vps-control-hosting/site-backup-retired")
    for path,owner,group,mode in ((queue,agent.pw_uid,agent.pw_gid,0o700),(state,0,agent.pw_gid,0o750),(retired.parent,0,0,0o700)):
        require(not os.path.lexists(path),"backup queue fixture occupied")
        path.mkdir(mode=mode);os.chown(path,owner,group);path.chmod(mode)
    # ReadWritePaths names exact optional existing lock file only. Only fixture.
    unit_path=Path("/etc/systemd/system")/unit
    require(unit_path.is_file() and unit_path.stat().st_uid==0,"fixture unit missing")
    actual=(BASE/"installer/templates"/unit).read_text()
    unit_path.write_text(actual)
    run("/usr/bin/systemd-analyze","verify",str(unit_path));run("/usr/bin/systemctl","daemon-reload")
    def invoke():
        try:run("/usr/bin/systemctl","start",unit,timeout=60)
        finally:print(run("/usr/bin/journalctl","--no-pager","-n","25","-u",unit,timeout=10,success=None).stdout,flush=True)
    def request(job,params):
        path=queue/(job+".hosting-request")
        fixed(path,json.dumps(params),mode=0o600);os.chown(path,agent.pw_uid,agent.pw_gid)
        return path
    # Existing synthetic cipher identity without setup directories must be
    # classified review, never silently adopted.
    invoke() # idle, no mutation
    readiness=state/"site-backup-ready.json";r=json.loads(readiness.read_text());info=readiness.lstat()
    require(r["status"]=="review" and r["reason"]=="partial-setup" and r["build"]==(APP/"BUILD").read_text().strip()
            and info.st_uid==0 and info.st_gid==agent.pw_gid and stat.S_IMODE(info.st_mode)==0o640,
            "backup readiness projection divergent")
    # Actual deployed agent's source is outside the panel tree. Exercise
    # the real installed path as unprivileged agent, not only the checkout.
    installed=Path("/opt/vps-control/agent/server.py")
    require(not os.path.lexists(installed),"installed agent fixture occupied")
    fixed(installed,(APP/"agent/src/server.py").read_text())
    probe="import sys;sys.path.insert(0,'/opt/vps-control/agent');from server import site_backup_readiness,active_build;print(active_build(),site_backup_readiness()['status'])"
    def agent_ready(expected):
        require(run("/usr/sbin/runuser","-u","vps-control-agent","--","/usr/bin/python3","-I","-B","-c",probe).stdout.strip()==(APP/"BUILD").read_text().strip()+" "+expected,
                "installed agent readiness projection unreadable")
    agent_ready("review")
    # Only the exact synthetic cipher account created earlier in this same
    # disposable container; verify it has no processes before retiring it.
    import grp
    from site_backup_keyring import CIPHER,cipher_account
    from site_backup_quiescence import require_only_uid_process
    from site_backup_setup import SETUP,initialize,existing
    from site_hosting_transaction import journal
    from site_backup_transaction import digest
    site={"uid":pwd.getpwnam("vps-site-backupfixture").pw_uid}
    cipher_uid,_=cipher_account(site);require_only_uid_process(cipher_uid)
    run("/usr/sbin/userdel",CIPHER)
    try:grp.getgrnam(CIPHER)
    except KeyError:pass
    else:run("/usr/sbin/groupdel",CIPHER)
    invoke();r=json.loads(readiness.read_text());require(r["status"]=="not-prepared" and r["reason"]=="not-prepared","clean setup not recognized");agent_ready("not-prepared")
    # Real sysusers and root-private storage creation in this disposable host.
    # The production plan/approval and host inventory are not simulated here.
    SETUP.mkdir(mode=0o700)
    record=SETUP/("c"*32+".json")
    fixture_plan={"version":1,"operation":"initialize","site":site,"source":digest({"fixture":"synthetic inventory"}),
                  "release":digest({"fixture":"synthetic release"}),"services":digest({"fixture":"no active site"}),"confinement":None}
    journal(record,{"phase":"preparing","plan":fixture_plan},initial=True)
    initialize(site);require(existing(site),"real setup account and private dirs not proved")
    journal(record,{"phase":"done","plan":fixture_plan})
    invoke();r=json.loads(readiness.read_text());require(r["status"]=="prepared" and r["reason"]=="ready","prepared backup not recognized");agent_ready("prepared")
    print("OK real disposable sysusers dedicated cipher identity and exact root-private storage; readiness review/initialize/prepared.",flush=True)
    normal=request("a4a39913-5ffa-47e7-936e-dc1577b9b14f",{"slug":"backupfixture","action":"reserve"})
    invoke();require(normal.exists(),"dedicated worker consumed ordinary operation")
    normal.unlink() # disposable synthetic queue only
    job="a4a39913-5ffa-47e7-936e-dc1577b9b150"
    params={"action":"backup-site-plan","slug":"backupfixture","fingerprint":"a"*64,"admitted_bytes":65536}
    pending=request(job,params)
    invoke()
    result=state/(job+".json");row=json.loads(result.read_text());info=result.lstat()
    require(row=={"status":"failed"} and info.st_uid==0 and info.st_gid==agent.pw_gid
            and stat.S_IMODE(info.st_mode)==0o640 and not pending.exists() and not any(retired.iterdir()),
            "dedicated plan refusal or retirement not proved")
    # Match the real initialize worker's primary group (root:agent),
    # while the dedicated worker runs root:root. The 0700 boundary still
    # denies the agent identity traverse/read access.
    os.chown(retired,0,agent.pw_gid)
    require(stat.S_IMODE(retired.stat().st_mode)==0o700,"retirement privacy changed")
    run("/usr/sbin/runuser","-u","vps-control-agent","--","/usr/bin/test","-x",str(retired),success=False)
    # An actual key-plan request takes the same dedicated dispatch path;
    # no real site manifest exists, so prove safe refusal and retirement.
    keyjob="a4a39913-5ffa-47e7-936e-dc1577b9b152"
    pending=request(keyjob,{"action":"backup-site-key-plan","slug":"backupfixture","fingerprint":"a"*64})
    invoke()
    require(json.loads((state/(keyjob+".json")).read_text())=={"status":"failed"}
            and not pending.exists() and not any(retired.iterdir()),"ordinary worker group retirement refused")
    print("OK root:agent mode 0700 retirement, exact key plan refused and retired; agent traverse denied.",flush=True)
    job="a4a39913-5ffa-47e7-936e-dc1577b9b151"
    pending=request(job,{**params,"action":"backup-site-apply","approval":"b"*64,"snapshot":True})
    result=state/(job+".json");fixed(result,'{"status":"running","action":"backup-site-apply"}',0o640)
    os.chown(result,0,agent.pw_gid)
    invoke()
    require(json.loads(result.read_text())=={"status":"review"} and not pending.exists() and not any(retired.iterdir()),
            "interrupted backup replay/retirement refused")
    print("OK actual dedicated backup worker idle, ordinary action preserved, protected plan refusal and interrupted apply no-replay.",flush=True)

def main():
    ensure_disposable();copy_code()
    sys.path.insert(0,str(APP/"installer/debian"))
    release_cross_mount();firewall()
    print(run("/usr/bin/env","VPS_CONTROL_CI_DISPOSABLE=1","/usr/bin/python3","-I","-B",str(BASE/"tests/integration/site_firewall_systemd_transaction_smoke.py"),timeout=120).stdout,flush=True)
    sftp_restricted_worker()
    alias_result=run("/usr/bin/env","VPS_CONTROL_CI_DISPOSABLE=1","/usr/bin/python3","-I","-B",str(BASE/"tests/integration/site_sftp_name_systemd_smoke.py"),timeout=180,success=None)
    print(alias_result.stdout[-2000:],flush=True)
    if alias_result.returncode:
        print(alias_result.stderr[-8500:],file=sys.stderr,flush=True)
        raise RuntimeError("fixture de login curto SFTP recusada")
    certbot_renewal_mode();maria();backup_cgroup();backup_transaction();backup_restore_scope();active_backup();active_restore_archive();active_restore_scope();backup_queue();sftp_recovery();sftp_alias_lifecycle();private_site_log()
if __name__=="__main__":main()
