"""Root-only Cloudflare adapter for a previously reserved site.

DNS names/addresses come only from verified hosting inventory and a separate
root-managed allowlist. Credentials never enter argv, stdout, SQLite or PHP.
"""
import argparse
import getpass
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_cloudflare import Cloudflare
from site_cloudflare_zone_policy import ZonePolicy
from site_specs import SiteSpec, domain_name

CONFIG = Path("/etc/vps-control-panel/cloudflare.json")
SECRET = Path("/etc/vps-control-panel/cloudflare.token")


def secure_read(path, limit):
    path = Path(path)
    parent = path.parent.lstat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0
            or parent.st_mode & 0o022):
        raise ValueError("diretorio de credencial inseguro")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600
                or not 1 <= info.st_size <= limit):
            raise ValueError("arquivo de credencial inseguro")
        data = os.read(fd, limit + 1)
        if len(data) != info.st_size or len(data) > limit:
            raise ValueError("arquivo de credencial alterado")
        return data
    finally:
        os.close(fd)


def validate_config(config):
    return set(ZonePolicy.parse(config).allowed_domains)


def operation(site, names, ips, config, token, *, apply=False, client_type=Cloudflare,on_created=None):
    """Plan all names before any mutation; stop on inconclusive results."""
    policy = ZonePolicy.parse(config)
    if (not isinstance(site, SiteSpec) or site.local or not isinstance(names, list)
            or not 1 <= len(names) <= 10 or len(set(names)) != len(names)
            or site.domain not in names or not all(policy.permits(name) for name in names)
            or type(apply) is not bool):
        raise ValueError("site ou dominio nao aprovado para Cloudflare")
    client = client_type(token, config["zone_id"], config["zone_name"])
    sites = [SiteSpec(site.slug, name) for name in sorted(names)]
    planned = [record for item in sites for record in client.plan(item, ips)]
    if not apply:
        return {"domains": sorted(names), "missing": planned, "written": False}
    # Each underlying API creation independently revalidates the exact origin.
    # Partial remote writes must be reviewed; never delete unrelated DNS.
    options={"confirm":True}
    if on_created is not None:options["on_created"]=on_created
    created = sum(len(client.create_missing(item, ips, **options)) for item in sites)
    remaining = [record for item in sites for record in client.plan(item, ips)]
    if remaining:
        raise RuntimeError("DNS incompleto apos criacao; revisar manualmente")
    return {"domains": sorted(names), "created_count": created, "written": True}


def execute(slug, apply, *, expected_fingerprint=None):
    import fcntl
    from activate_hosting_site import LOCK, load, read_ips, verify_account
    if os.geteuid() != 0:
        raise ValueError("requer root")
    fd = os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_nlink != 1 or info.st_mode & 0o022):
            raise ValueError("trava de manutencao insegura")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if expected_fingerprint is None:
            site,names,_,_=load(slug)  # legacy direct CLI remains PHP only
            target=None
        else:
            from site_publication_inventory import load as load_target
            target,state,_=load_target(slug)
            if state!="reserved" or target.site.local or target.fingerprint!=expected_fingerprint:
                raise ValueError("inventario mudou apos autorizacao")
            site,names=target.site,list(target.names)
            if target.runtime!="php":
                from activate_python_http import verify_runtime
                verify_runtime(target)
        verify_account(site)
        # Parse errors are reported generically, not with the file's contents.
        try:
            from site_cloudflare_registry import select_credentials
            config,token=select_credentials(names)
        except (ValueError, OSError):
            raise ValueError("configuracao Cloudflare ausente ou invalida") from None
        ips=read_ips()
        callback=None
        if apply:
            from contextlib import closing
            import bind_site_inventory as inventory
            from site_publication_inventory import snapshot
            from site_dns_ownership import DnsOwnership
            inventory.safe_database(inventory.DATABASE)
            with closing(inventory.connect(inventory.DATABASE,True)) as db:
                db.execute("BEGIN")
                current,state,_=snapshot(db,slug)
                if current.site!=site or state!="reserved" or list(current.names)!=sorted(names):
                    raise ValueError("inventario alterado")
                if (target is None and current.runtime!="php") or (target is not None and current!=target):
                    raise ValueError("inventario mudou apos autorizacao")
                target=current
            if expected_fingerprint is not None and target.fingerprint!=expected_fingerprint:
                raise ValueError("inventario mudou apos autorizacao")
            # Only the returned and independently re-queried ID of a new
            # record is recorded. Legacy/preexisting records remain unowned.
            ownership=DnsOwnership(target,ZonePolicy.parse(config),ips)
            ownership.read()  # fail closed before any remote writes
            callback=ownership.record
        return operation(site, names, ips, config, token, apply=apply,on_created=callback)
    finally:
        os.close(fd)


def verify_setup(config, token, reserved_names, occupied_names, *, client_type=Cloudflare):
    policy=ZonePolicy.parse(config)
    allowed=set(policy.allowed_domains)
    if not allowed <= reserved_names or allowed & occupied_names:
        raise ValueError("somente nomes reservados e ainda nao publicados")
    client=client_type(token,config["zone_id"],config["zone_name"])
    client.verify_zone()
    for name in sorted(allowed | ({policy.zone_name} if policy.mode=="zone" else set())):client.records(name)
    return allowed


def save_configuration(config,token,*,selected_slug=None,confirm=lambda allowed:True):
    """Root adapter: verify inventory and remote read access, then create private files."""
    import fcntl
    from contextlib import closing
    import activate_hosting_site as hosting
    import bind_site_inventory as inventory
    from site_hosting_guard import occupied_nginx_names
    from site_hosting_transaction import create,sync_directory
    if os.geteuid()!=0:raise ValueError("requer root")
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_nlink!=1 or info.st_mode&0o022:
            raise ValueError("trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        parent=CONFIG.parent.lstat()
        if not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=0 or parent.st_mode&0o022:
            raise ValueError("diretorio inseguro")
        if os.path.lexists(CONFIG) or os.path.lexists(SECRET):
            raise ValueError("configuracao existente; revisao root necessaria")
        if selected_slug is not None:
            site,names,_,_=hosting.load(selected_slug)
            hosting.verify_account(site)
            config={**config,"allowed_domains":names}
            reserved=set(names)
        else:
            inventory.safe_database(inventory.DATABASE)
            with closing(inventory.connect(inventory.DATABASE,True)) as db:
                reserved={row[0] for row in db.execute("SELECT d.domain FROM site_domains d JOIN sites s ON s.id=d.site_id WHERE s.state='reserved' AND s.local_only=0")}
        dump=hosting.run("/usr/sbin/nginx","-T",capture_output=True,text=True)
        if "conflicting server name" in dump.stderr.lower():raise ValueError("conflito Nginx")
        allowed=verify_setup(config,token,reserved,occupied_nginx_names(dump.stdout))
        if not confirm(allowed):return False
        raw=(token+"\n").encode("ascii")
        if os.path.lexists(CONFIG) or os.path.lexists(SECRET):raise ValueError("destino ocupado")
        create(SECRET,raw,0o600)
        try:
            create(CONFIG,(json.dumps(config,sort_keys=True)+"\n").encode("ascii"),0o600)
            sync_directory(CONFIG.parent)
        except BaseException:
            if not os.path.lexists(CONFIG) and secure_read(SECRET,256)==raw:
                SECRET.unlink();sync_directory(SECRET.parent)
            raise
        return True
    finally:os.close(fd)


def configure():
    """Read token without echo; never pass a credential as a command argument."""
    import warnings
    if os.geteuid()!=0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("requer terminal root interativo")
    config={"zone_name":input("Zona DNS: ").strip(),"zone_id":input("ID da zona: ").strip(),
            "allowed_domains":input("Nomes reservados aprovados (separados por espaco): ").split()}
    with warnings.catch_warnings():
        warnings.simplefilter("error",getpass.GetPassWarning)
        token=getpass.getpass("Token Cloudflare (entrada oculta): ").strip()
    def confirm(allowed):
        print("Zona ativa e consulta DNS aprovadas. Nomes:",", ".join(sorted(allowed)))
        return input("Gravar credencial local? Digite CONFIRMAR: ").strip()=="CONFIRMAR"
    if save_configuration(config,token,confirm=confirm):
        print("OK: credencial e allowlist root gravadas; nenhum DNS alterado.")
    else:print("Cancelado; nenhum arquivo criado.")


def configure_envelope(value):
    """Only an encrypted token and bounded zone/slug fields reach the root worker."""
    from cloudflare_ingress import decrypt
    import re
    if (not isinstance(value,dict) or set(value)!={"slug","action","zone_name","zone_id","ciphertext"}
            or value["action"]!="dns-configure" or not isinstance(value["slug"],str)
            or not re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",value["slug"])
            or not isinstance(value["zone_id"],str) or not re.fullmatch(r"[a-f0-9]{32}",value["zone_id"])):
        raise ValueError("pedido de configuracao invalido")
    zone=domain_name(value["zone_name"],local=False)
    token=decrypt(value["ciphertext"])
    return save_configuration({"zone_name":zone,"zone_id":value["zone_id"]},token,selected_slug=value["slug"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("plan", "create", "configure", "configure-envelope"))
    parser.add_argument("slug", nargs="?")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if args.confirm != (args.action in ("create","configure-envelope")) or (args.slug is None) != (args.action in ("configure","configure-envelope")):
        parser.error("criacao exige confirmacao explicita")
    try:
        if args.action == "configure":
            configure();return
        if args.action == "configure-envelope":
            raw=sys.stdin.buffer.read(2049)
            if len(raw)>2048:raise ValueError("envelope muito extenso")
            configure_envelope(json.loads(raw))
            print("OK configuracao Cloudflare");return
        result = execute(args.slug, args.action == "create")
        print(json.dumps(result, ensure_ascii=True))
    except (ValueError, OSError, RuntimeError, getpass.GetPassWarning):
        # An ambiguous remote mutation is not retried automatically.
        sys.exit("FALHA: operacao Cloudflare recusada ou inconclusiva; revisar configuracao e DNS.")


if __name__ == "__main__":
    main()
