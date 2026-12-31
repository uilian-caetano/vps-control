"""Scoped Certbot deploy hook for managed hosting certificates only."""
import fcntl
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import activate_hosting_site as hosting
from activate_hosting_tls import (active, contact, reload_nginx, root_dir,
                                  verify_certificate, probe_https)
from site_hosting_tls_plan import plan
from site_hosting_tls_transaction import read_record
from site_hosting_transaction import check_file, check_link, create, digest, sync_directory

HOOK = Path("/etc/letsencrypt/renewal-hooks/deploy/90-vps-control-hosting")
SCRIPT = (b"#!/bin/sh\n"
          b"case \"$RENEWED_LINEAGE\" in\n"
          b"  /etc/letsencrypt/live/vps-control-*) exec /usr/bin/python3 -I -B /opt/vps-control-panel/installer/debian/site_tls_renew_hook.py ;;\n"
          b"  *) exit 0 ;;\n"
          b"esac\n")
LINEAGE = re.compile(r"/etc/letsencrypt/live/vps-control-([a-z][a-z0-9-]{1,18}[a-z0-9])\Z")


def managed_slug(value):
    if not isinstance(value, str):
        return None
    match = LINEAGE.fullmatch(value)
    return match.group(1) if match else None


def install_hook():
    """Install exclusively, or confirm the exact already-installed hook."""
    if os.geteuid() != 0:
        raise RuntimeError("requer root")
    for path in (Path("/etc"), Path("/etc/letsencrypt"), HOOK.parent.parent, HOOK.parent):
        root_dir(path)
    if os.path.lexists(HOOK):
        info = HOOK.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o755 or info.st_size != len(SCRIPT)
                or HOOK.read_bytes() != SCRIPT):
            raise RuntimeError("gancho Certbot existente divergente")
        return
    create(HOOK, SCRIPT, 0o755)
    sync_directory(HOOK.parent)


def renewed(lineage, domains):
    slug = managed_slug(lineage)
    if slug is None:
        return "unmanaged"
    if os.geteuid() != 0:
        raise RuntimeError("requer root")
    root_dir(hosting.STATE)
    journal = hosting.STATE / ("tls-"+slug+".json")
    record = read_record(journal)
    # Certbot can invoke deploy hooks during initial issuance while the
    # activation transaction holds the maintenance lock. That transaction
    # is responsible for its own validated reload.
    if record.get("status") == "preparing":
        return "activation_in_progress"
    if record.get("status") != "active":
        raise RuntimeError("TLS exige revisao")
    fd = os.open(hosting.LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_nlink != 1 or info.st_mode & 0o022):
            raise RuntimeError("trava de manutencao insegura")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        from site_publication_inventory import load
        target,status,occupied=load(slug)
        if target.runtime!="php":
            from activate_python_tls import renew_locked
            return renew_locked(target,status,occupied,lineage,domains)
        site,names,occupied,_ = active(slug)
        candidate=plan(site,names,hosting.read_ips(),hosting.dns_answers(site,names),
                       occupied,contact=contact())
        if (not isinstance(domains,str) or len(domains)>2530 or set(domains.split()) != set(names)
                or candidate["lineage"] != lineage or read_record(journal) != {
                    "slug":slug,"domains":candidate["domains"],"status":"active",
                    "http_sha256":digest(candidate["original"].encode("ascii")),
                    "https_sha256":digest(candidate["https"].encode("ascii"))}):
            raise RuntimeError("inventario de renovacao divergente")
        config=Path("/")/candidate["nginx_file"]
        link=Path("/etc/nginx/sites-enabled")/config.name
        check_file(config,candidate["https"].encode("ascii"))
        check_link(link,config)
        hosting.verify_account(site)
        hosting.services()
        verify_certificate(candidate)
        hosting.syntax()
        reload_nginx()
        probe_https(candidate,site)
        from activate_hosting_tls import lineage as verified_lineage
        from site_tls_status import publish
        publish(candidate,verified_lineage(candidate)["cert"])
        return "renewed"
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        print("VPS Control TLS:",renewed(os.environ.get("RENEWED_LINEAGE"),
                                         os.environ.get("RENEWED_DOMAINS")))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        sys.exit("FALHA: renovacao TLS exige revisao; nao altere os arquivos Certbot manualmente.")
