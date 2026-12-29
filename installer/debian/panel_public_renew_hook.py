"""Scope Certbot deploy hooks strictly to the installed administrative lineage."""
import fcntl
import os
from pathlib import Path
import stat
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import panel_public_admin as admin
import activate_hosting_site as hosting
import activate_hosting_tls as tls
from panel_public_plan import plan
from site_hosting_transaction import check_file,check_link,create,digest,require,sync_directory
from site_hosting_tls_transaction import read_record
from site_dns import lookup
from site_specs import SiteSpec

HOOK=Path("/etc/letsencrypt/renewal-hooks/deploy/91-vps-control-public-panel")
SCRIPT=(b"#!/bin/sh\nexec /usr/bin/python3 -I -B /opt/vps-control-panel/installer/debian/panel_public_renew_hook.py\n")


def check_hook():
    require(os.geteuid()==0,"requer root")
    for path in (HOOK.parent.parent.parent,HOOK.parent.parent,HOOK.parent):tls.root_dir(path)
    if os.path.lexists(HOOK):
        info=HOOK.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==0o755 and info.st_size==len(SCRIPT)
                and HOOK.read_bytes()==SCRIPT,"gancho administrativo existente divergente")


def install_hook():
    check_hook()
    if not os.path.lexists(HOOK):
        create(HOOK,SCRIPT,0o755);sync_directory(HOOK.parent)


def scope(settings,lineage,domains):
    expected="/etc/letsencrypt/live/"+settings["domain"]
    if lineage!=expected:return False
    require(isinstance(domains,str) and domains.split()==[settings["domain"]],"nomes de renovacao divergentes")
    return True


def renewed(lineage,domains):
    require(os.geteuid()==0,"requer root")
    if not os.path.lexists(admin.CONFIG):return "unmanaged"
    settings=admin.read_config()
    if not scope(settings,lineage,domains):return "unmanaged"
    tls.root_dir(admin.STATE)
    require(stat.S_IMODE(admin.STATE.lstat().st_mode)==0o700,"diario administrativo inseguro")
    journal=admin.STATE/"panel.json"
    record=read_record(journal)
    if record.get("status")=="preparing":
        require(record.get("domain")==settings["domain"] and record.get("lineage")==lineage,"diario divergente")
        return "activation_in_progress"
    require(record.get("status")=="active","renovacao exige revisao")
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,
                "trava administrativa insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        domain=settings["domain"]
        candidate=plan(domain,settings["port"],hosting.read_ips(),
                       lookup(SiteSpec("panel-public",domain),timeout=1.0),set(),set(),
                       allow_ips=settings["allow_ips"],allow_public=settings["allow_public"],
                       reject_standard_port=settings["reject_standard_port"])
        require(read_record(journal)=={"domain":domain,"port":candidate["port"],"addresses":candidate["addresses"],
                "webroot":candidate["webroot"],"lineage":lineage,"config_sha256":digest(candidate["config"].encode("ascii")),
                "challenge_sha256":digest(candidate["challenge"].encode("ascii")),"status":"active"},
                "diario administrativo divergente")
        require(admin.build_plan(settings,"active",candidate)==candidate,"inventario administrativo divergente")
        check_file(admin.NGINX,candidate["config"].encode("ascii"));check_link(admin.ENABLED,admin.NGINX)
        admin.verify_certificate(candidate);admin.syntax();tls.reload_nginx()
        admin.probe_https(candidate,settings)
        return "renewed"
    finally:os.close(fd)


if __name__=="__main__":
    try:
        result=renewed(os.environ.get("RENEWED_LINEAGE"),os.environ.get("RENEWED_DOMAINS"))
        if result!="unmanaged":print("VPS Control panel TLS:",result)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        sys.exit("FALHA: renovacao administrativa exige revisao.")
