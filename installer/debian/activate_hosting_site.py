"""Debian root adapter for initial HTTP hosting activation (no DNS or TLS writes)."""
import argparse
from contextlib import closing
import fcntl
import time
import ipaddress
import json
import os
from pathlib import Path
import pwd
import secrets
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bind_site_inventory as inventory
from provision_site_account import manifest_path, read_manifest, state_lock, verify
from hosting_runtime import admission_profile, mixed_capacity, available_memory, total_memory, IDLE, IDLE_NAME
from site_dns import lookup_public
from site_hosting_guard import occupied_nginx_names, safe_pool_inventory, wait_http_probe
from site_hosting_plan import plan,match_http_plan
from site_hosting_transaction import activate,check_file,directory
from site_specs import SiteSpec

STATE = Path("/var/lib/vps-control-hosting")
IP_CONFIG = Path("/etc/vps-control-panel/public-hosting.json")
LOCK = Path("/run/lock/vps-control-panel-dev.lock")
UNITS = ("nginx.service", "php8.4-fpm.service",
         "vps-control-panel-web.service", "vps-control-panel-fpm.service")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args, **kwargs):
    return subprocess.run(list(args), check=True, timeout=kwargs.pop("timeout", 20), env=ENV, **kwargs)


def read_ips(path=IP_CONFIG):
    """Only the operator-controlled file is authoritative, not web inputs or DNS."""
    parent = path.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == 0 and not parent.st_mode & 0o022,
            "diretorio de IPs inseguro")
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
            and not info.st_mode & 0o022 and info.st_size <= 4096,
            "inventario de IP publico inseguro")
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict) and set(value) == {"approved_ips"}
            and isinstance(value["approved_ips"], list) and 1 <= len(value["approved_ips"]) <= 4,
            "inventario de IP publico invalido")
    parsed = {str(ipaddress.ip_address(item)) for item in value["approved_ips"] if isinstance(item, str)}
    require(len(parsed) == len(value["approved_ips"]) and all(ipaddress.ip_address(item).is_global for item in parsed),
            "IP publico invalido")
    return parsed


def snapshot(db, slug, allowed=("reserved",)):
    column="runtime" if db.execute("PRAGMA user_version").fetchone()[0]==6 else "'php' AS runtime"
    row = db.execute("SELECT id, primary_domain, local_only, state,"+column+" FROM sites WHERE slug=?", (slug,)).fetchone()
    require(row is not None and row[2] == 0 and row[3] in allowed and row[4]=="php",
            "site publico reservado obrigatorio")
    site = SiteSpec(slug, row[1])
    inventory.validate_domains(db, site)
    names = sorted(item[0] for item in db.execute("SELECT domain FROM site_domains WHERE site_id=?", (row[0],)))
    require(len(names) <= 10, "limite inicial de 10 nomes por hospedagem ativa")
    occupied = {item[0] for item in db.execute("SELECT domain FROM site_domains WHERE site_id!=?", (row[0],))}
    return site, names, occupied, row[3]


def load(slug):
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE, True)) as db:
        db.execute("BEGIN")
        return snapshot(db, slug)


def verify_account(site):
    fd = state_lock()
    try:
        verify(site, read_manifest(manifest_path(site.slug)))
    finally:
        os.close(fd)


def services():
    for unit in UNITS:
        run("/usr/bin/systemctl", "is-active", "--quiet", unit)


def syntax():
    run("/usr/sbin/php-fpm8.4", "-t", capture_output=True)
    checked = run("/usr/sbin/nginx", "-t", capture_output=True, text=True)
    require("conflicting server name" not in checked.stderr.lower(), "conflito Nginx")


def reload_services():
    run("/usr/bin/systemctl", "reload", "php8.4-fpm.service")
    run("/usr/bin/systemctl", "reload", "nginx.service")


def dns_answers(site, names):
    return {name: lookup_public(SiteSpec(site.slug, name), timeout=2.0) for name in names}


def runtime_conflicts(site, names):
    dump = run("/usr/sbin/nginx", "-T", capture_output=True, text=True)
    require("conflicting server name" not in dump.stderr.lower(), "conflito Nginx preexistente")
    require(not (set(names) & occupied_nginx_names(dump.stdout)), "dominio ja configurado no Nginx")
    pool_dir = Path("/etc/php/8.4/fpm/pool.d")
    contents = []
    for path in pool_dir.glob("*.conf"):
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
                and info.st_size <= 1024 * 1024, "pool FPM preexistente inseguro")
        contents.append(path.read_text(encoding="utf-8"))
    safe_pool_inventory(contents, site.user, site.socket)
    require(not os.path.lexists(site.socket), "socket FPM ocupado")


def transition(slug, domain, aliases, action):
    """Only the panel UID writes SQLite. Compare the exact inventory in a transaction."""
    require(os.geteuid() == pwd.getpwnam(inventory.PANEL).pw_uid, "conta do painel obrigatoria")
    require(action in ("activate", "restore"), "acao invalida")
    site = SiteSpec(slug, domain)
    names = json.loads(aliases)
    require(isinstance(names, list) and all(isinstance(name, str) for name in names)
            and len(names) <= 100, "aliases invalidos")
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE, False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            current, current_names, _, state = snapshot(db, slug, ("reserved", "active"))
            require(current == site and sorted(names) == current_names, "inventario alterado")
            expected, target = ("reserved", "active") if action == "activate" else ("active", "reserved")
            if action == "restore" and state == target:
                return
            cursor = db.execute("UPDATE sites SET state=? WHERE slug=? AND state=?", (target, slug, expected))
            require(cursor.rowcount == 1, "estado de inventario alterado")


def set_state(site, names, action):
    run("/usr/sbin/runuser", "-u", inventory.PANEL, "--", "/usr/bin/python3", "-I", "-B",
        str(Path(__file__).resolve()), "transition", site.slug, site.domain, json.dumps(names), action)


_PROBE_SCRIPT = """import os,sys,stat
path,nonce,action=sys.argv[1:]
data=("<?php header('Content-Type: text/plain'); echo '"+nonce+"';").encode('ascii')
if action=='create':
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
    try:
        os.fchmod(fd,0o644)
        with os.fdopen(fd,'wb',closefd=False) as out: out.write(data)
    finally: os.close(fd)
else:
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size!=len(data) or os.read(fd,len(data)+1)!=data:
            raise RuntimeError('probe alterado')
        os.unlink(path)
    finally: os.close(fd)
"""


def probe(site, candidate):
    """Run the transient verification PHP file under the site UID, never root."""
    nonce = secrets.token_hex(16)
    name = "vps-probe-" + nonce + ".php"
    path = str(Path(site.root) / name)
    args = ["/usr/sbin/runuser", "-u", site.user, "--", "/usr/bin/python3", "-I", "-B",
            "-c", _PROBE_SCRIPT, path, nonce]
    run(*args, "create")
    try:
        families = {ipaddress.ip_address(item).version for item in candidate["addresses"]}
        hosts = (["127.0.0.1"] if 4 in families else []) + (["::1"] if 6 in families else [])
        deadline = time.monotonic() + 12
        for address in hosts:
            for domain in candidate["domains"]:
                wait_http_probe(address, domain, name, nonce, deadline)
        services()
    finally:
        run(*args, "remove")


def pool_budget(db,ips,*,pool_dir, state, python_verified=False):
    """Count canonical PHP pools in one verified inventory snapshot."""
    from site_publication_inventory import snapshot as publication_snapshot
    from site_removal_public import expected_dns
    from site_hosting_tls_transaction import read_record
    directory(pool_dir);directory(state,private=True)
    check_file(pool_dir/IDLE_NAME,IDLE)
    expected={pool_dir/IDLE_NAME};workers=0
    rows=db.execute("SELECT slug FROM sites WHERE state='active' AND local_only=0 ORDER BY slug LIMIT 101").fetchall()
    require(len(rows)<=100,"limite de pools")
    for (slug,) in rows:
        target,site_state,occupied=publication_snapshot(db,slug)
        require(site_state=="active" and not target.site.local,"inventario de pools divergente")
        if target.runtime!="php":
            require(python_verified,"Python requer inventario independente")
            continue
        answers=expected_dns(target,ips)
        record=read_record(state/(slug+".json"))
        candidate,count=match_http_plan(target.site,list(target.names),ips,answers,occupied,record,status="active")
        key="etc/php/8.4/fpm/pool.d/vps-site-"+slug+".conf"
        path=pool_dir/("vps-site-"+slug+".conf")
        check_file(path,candidate["files"][key].encode("ascii"))
        require(path not in expected,"pool duplicado")
        expected.add(path);workers+=count
    require(set(pool_dir.glob("*.conf"))==expected,"pool PHP externo ou ausente; revisao necessaria")
    return workers


def active_worker_budget(ips,*,pool_dir=Path("/etc/php/8.4/fpm/pool.d"),state=STATE):
    """Legacy PHP-only proof; reject Python sites rather than undercount."""
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        db.execute("BEGIN")
        return pool_budget(db,ips,pool_dir=pool_dir,state=state)


def hosting_budget(ips,*,pool_dir=Path("/etc/php/8.4/fpm/pool.d"),state=STATE):
    """One snapshot for PHP and independently verified Python memory maxima."""
    from site_python_runtime import configured_budget
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        db.execute("BEGIN")
        python_limits=configured_budget(db)
        php_workers=pool_budget(db,ips,pool_dir=pool_dir,state=state,python_verified=True)
        return php_workers,python_limits


def hosting_capacity_inventory(ips,*,pool_dir=Path("/etc/php/8.4/fpm/pool.d"),state=STATE):
    """Single verified DB snapshot, retaining independent optional reservations."""
    from site_python_runtime import configured_budget
    from site_optional_database_host_inventory import managed_budget
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        db.execute("BEGIN")
        python_limits=configured_budget(db)
        php_workers=pool_budget(db,ips,pool_dir=pool_dir,state=state,python_verified=True)
        return php_workers,python_limits,managed_budget(db)


def hosting_capacity_budget(ips,*,pool_dir=Path("/etc/php/8.4/fpm/pool.d"),state=STATE):
    """Compatibility projection for PHP/Python capacity only."""
    workers,limits,optional=hosting_capacity_inventory(ips,pool_dir=pool_dir,state=state)
    return workers,limits,optional.total


def select_workers(ips):
    workers,limits,optional=hosting_capacity_budget(ips)
    return admission_profile(available_memory(),workers,prefer_light=total_memory()<=1024*1024,python_limits=limits,optional_mib=optional)


def enable(slug,*,expected_fingerprint=None):
    require(os.geteuid() == 0, "requer root")
    SiteSpec(slug, "probe.example.com")
    fd = os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and not info.st_mode & 0o022, "trava de manutencao insegura")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        STATE.mkdir(mode=0o700, exist_ok=True)
        site, names, occupied, _ = load(slug)
        if expected_fingerprint is not None:
            from site_publication_inventory import load as publication_load
            target,_,_=publication_load(slug)
            require(target.fingerprint==expected_fingerprint and target.site==site and list(target.names)==sorted(names),"inventario mudou apos autorizacao")
        ips = read_ips()
        answers = dns_answers(site, names)
        workers=select_workers(ips)
        # The account-bound CLI drops UID/GID before creating the private
        # diagnostic path. No privileged writer touches tenant log files.
        verify_account(site)
        log_cli=Path(__file__).resolve().parent/"site_log_cli.py"
        subprocess.run(["/usr/bin/python3","-I","-B",str(log_cli),site.slug,
                        "prepare","php-error.log","--confirm"],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)

        def preflight(candidate):
            require(load(slug) == (site, names, occupied, "reserved"), "inventario alterado")
            verify_account(site)
            services()
            syntax()
            runtime_conflicts(site, names)
            current,python_limits,optional=hosting_capacity_budget(ips)
            mixed_capacity(available_memory(),current+workers,python_limits,optional_mib=optional)
            require(plan(site, names, read_ips(), dns_answers(site, names), occupied,workers=workers,private_logs=True) == candidate,
                    "DNS ou IP aprovado alterado")

        activate(site, names, ips, answers, occupied, base=Path("/"), state=STATE,
                 preflight=preflight, syntax=syntax, reload_services=reload_services,
                 probe=lambda candidate: probe(site, candidate),
                 mark_active=lambda _: set_state(site, names, "activate"),
                 restore_reserved=lambda _: set_state(site, names, "restore"),
                 probe_previous=services,workers=workers,private_logs=True)
    finally:
        os.close(fd)
    print("OK hospedagem HTTP ativa; DNS e certificados preservados.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("activate", "transition"))
    parser.add_argument("slug")
    parser.add_argument("domain", nargs="?")
    parser.add_argument("aliases", nargs="?")
    parser.add_argument("change", nargs="?")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if args.action == "activate":
        require(args.confirm and args.domain is None and args.aliases is None and args.change is None,
                "confirmacao administrativa obrigatoria")
        enable(args.slug)
    else:
        require(not args.confirm and args.domain and args.aliases and args.change, "argumentos invalidos")
        transition(args.slug, args.domain, args.aliases, args.change)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit("FALHA: " + str(error))
