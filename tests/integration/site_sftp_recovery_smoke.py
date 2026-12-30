"""Actual disposable root first-grant rollback under restricted worker caps.

Only synthetic user/inventory; real PAM, config, bind, daemon and root ledger.
No customer data, external network or administrative SSH mutation.
"""
import grp,json,os,pwd,subprocess,sys,uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"))
import site_sftp_mixed_lifecycle as lifecycle
from site_sftp_mixed_inventory import change
from site_sftp_mixed_store import read_registry
from site_sftp_auth_policy import pam_config,PAM_SERVICE
from site_sftp_password_pam import admin_snapshot,verify_policy
from site_sftp_identity import STATE
from site_sftp_systemd import assert_idle,require_stopped
from site_hosting_transaction import require,create,journal
from site_specs import SiteSpec
SITE=SiteSpec("recoverfixture","recoverfixture.test",local=True)
JOB="2f0a33fa-0f84-44fb-9a0a-6a0751cfa807"
FP="a"*64
ROOT=Path(SITE.root).parent
def boundary():
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0
            and Path("/.dockerenv").exists() and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable only")
def identity(slug):
    require(slug==SITE.slug,"synthetic slug only")
    a=pwd.getpwnam(SITE.user)
    return SITE,a.pw_uid,a.pw_gid
def load(slug):
    require(slug==SITE.slug,"synthetic slug only")
    return SimpleNamespace(site=SITE,fingerprint=FP),None,None
def stage():
    boundary();require(not os.path.lexists(STATE) and not ROOT.exists() and not os.path.lexists(Path("/etc/pam.d")/PAM_SERVICE),"fixture occupied")
    subprocess.run(["/usr/sbin/useradd","--system","--user-group","--no-create-home","--shell","/usr/sbin/nologin",SITE.user],check=True)
    _,uid,gid=identity(SITE.slug);www=grp.getgrnam("www-data").gr_gid
    ROOT.mkdir(mode=0o750,parents=True);os.chown(ROOT,uid,www)
    public=Path(SITE.root);public.mkdir(mode=0o750);os.chown(public,uid,www)
    sentinel=public/"keep.txt";create(sentinel,b"site must survive",0o640);os.chown(sentinel,uid,www)
    create(Path("/etc/pam.d")/PAM_SERVICE,pam_config().encode("ascii"),0o644)
    require(verify_policy(),"PAM fixture proof unavailable")
    STATE.mkdir(mode=0o700)
    raw=subprocess.run(["/usr/bin/php8.4","-r",'echo password_hash("fixture-unique-1234",PASSWORD_BCRYPT,["cost"=>12]);'],check=True,capture_output=True,timeout=10).stdout.decode("ascii")
    records=change([],SITE,uid,gid,"password",raw);hashes={SITE.user:raw}
    folder=STATE/"transactions"/JOB
    folder.parent.mkdir(mode=0o700);folder.mkdir(mode=0o700)
    row={"status":"review","old":[],"new":records}
    before=admin_snapshot([SITE.user]);runtime=lifecycle.Runtime();runtime.verify([],{})
    runtime.switch([],records,{},hashes,folder/"forward")
    runtime.verify(records,hashes);assert_idle()
    require(admin_snapshot([SITE.user])==before and read_registry(STATE)==[],"fixture grant unexpectedly committed")
    journal(folder/"lifecycle.json",row,initial=True)
    require(sentinel.read_bytes()==b"site must survive","site sentinel differs")
def recover():
    boundary();sentinel=Path(SITE.root)/"keep.txt";before=admin_snapshot([SITE.user])
    # Stub only the fixture inventory; process, account, files, mounts and PAM are real.
    from site_publication_inventory import load as real_load
    with patch("site_publication_inventory.load",load),patch.object(lifecycle,"live_identity",identity),patch.object(lifecycle,"interrupted_first_grant",wraps=lambda state,slug,fp: real_interrupted(state,slug,fp)):
        result=lifecycle.recover_first_grant_locked(SITE.slug,FP)
    require(result=={"status":"done","changed":True} and require_stopped(),"recovery not completed")
    require(read_registry(STATE)==[] and json.loads((STATE/"transactions"/JOB/"lifecycle.json").read_text())["status"]=="rolled_back","journal not restored")
    require(sentinel.read_bytes()==b"site must survive" and admin_snapshot([SITE.user])==before,"site or admin changed")
    require(not Path("/etc/vps-control-sftp/passwords").exists() and not Path("/etc/systemd/system/vps-control-sftp.service").exists(),"partial access remained")
    print("OK restricted SFTP recovery: genuine first grant rollback, password/mount/daemon removed, site preserved and administrative SSH unchanged.",flush=True)
original_interrupted=lifecycle.interrupted_first_grant
def real_interrupted(state,slug,fp):
    return original_interrupted(state,slug,fp,lookup=identity,load=load)
if __name__=="__main__":
    require(len(sys.argv)==2 and sys.argv[1] in ("stage","recover"),"fixture action")
    {"stage":stage,"recover":recover}[sys.argv[1]]()
