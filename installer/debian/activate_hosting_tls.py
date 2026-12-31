"""Debian root TLS adapter for a verified, active public hosting site."""
import argparse
from contextlib import closing
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import stat
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import activate_hosting_site as hosting
import bind_site_inventory as inventory
from site_acme_certificate import validate
from site_hosting_tls_plan import plan
from site_hosting_tls_transaction import enable, read_record
from site_hosting_transaction import check_file, check_link, digest
from site_specs import SiteSpec

CONTACT = Path("/etc/vps-control-panel/acme-contact.json")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def root_dir(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
            "diretorio TLS inseguro")


def contact():
    if not os.path.lexists(CONTACT):
        return None
    root_dir(CONTACT.parent)
    info = CONTACT.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= 1024,
            "configuracao ACME insegura")
    value = json.loads(CONTACT.read_text(encoding="utf-8"))
    require(isinstance(value, dict) and set(value) == {"email"} and isinstance(value["email"], str),
            "contato ACME invalido")
    return value["email"]


def active(slug):
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE, True)) as db:
        db.execute("BEGIN")
        return hosting.snapshot(db, slug, ("active",))


def prepare_challenge(candidate):
    root = Path(candidate["webroot"])
    base = Path("/var/lib/vps-control-acme")
    require(root == base / "challenges" / candidate["slug"], "webroot ACME divergente")
    for path in (base, base/"challenges", root, root/".well-known", root/".well-known/acme-challenge"):
        try:
            path.mkdir(mode=0o755)
        except FileExistsError:
            pass
        else:
            path.chmod(0o755)
        root_dir(path)
        require(stat.S_IMODE(path.lstat().st_mode) == 0o755, "webroot ACME deve ser root 0755")


def addresses(candidate):
    families = {ipaddress.ip_address(value).version for value in candidate["addresses"]}
    return (["127.0.0.1"] if 4 in families else []) + (["::1"] if 6 in families else [])


def probe_http(candidate):
    token = secrets.token_hex(24)
    root = Path(candidate["webroot"]) / ".well-known/acme-challenge"
    path = root / token
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "wb", closefd=False) as out:
            out.write(token.encode("ascii"))
    finally:
        os.close(fd)
    try:
        for host in addresses(candidate):
            for name in candidate["domains"]:
                conn = http.client.HTTPConnection(host, 80, timeout=3)
                try:
                    conn.request("GET", "/.well-known/acme-challenge/" + token, headers={"Host":name})
                    response = conn.getresponse()
                    require(response.status == 200 and response.read(128) == token.encode("ascii"),
                            "desafio HTTP nao confirmado")
                finally:
                    conn.close()
    finally:
        path.unlink()


def lineage(candidate):
    """Resolve only Certbot's expected root-owned symlinks to one archive generation."""
    name = "vps-control-" + candidate["slug"]
    base = Path("/etc/letsencrypt")
    live, archive = base/"live"/name, base/"archive"/name
    require(Path(candidate["lineage"]) == live, "linhagem TLS divergente")
    for path in (base, base/"live", base/"archive", live, archive):
        root_dir(path)
    files = {}
    generation = None
    for kind in ("cert", "chain", "fullchain", "privkey"):
        link = live/(kind+".pem")
        info = link.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid == 0, "link Certbot inseguro")
        target = link.resolve(strict=True)
        match = re.fullmatch(kind+r"([1-9][0-9]*)\.pem", target.name)
        require(target.parent == archive and match is not None, "arquivo fora da linhagem Certbot")
        require(generation is None or generation == match.group(1), "geracao Certbot divergente")
        generation = match.group(1)
        info = target.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and not info.st_mode & 0o022 and 0 < info.st_size <= 1024*1024,
                "arquivo Certbot inseguro")
        files[kind] = target
    require(files["fullchain"].read_bytes() == files["cert"].read_bytes()+files["chain"].read_bytes(),
            "cadeia TLS divergente")
    return files


def verify_certificate(candidate):
    files = lineage(candidate)
    for name in candidate["domains"]:
        validate(name, files["cert"], files["chain"], files["privkey"])
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(files["cert"].read_text("ascii"))).digest()


def probe_https(candidate, site):
    fingerprint = verify_certificate(candidate)
    token = secrets.token_hex(16)
    name = "vps-probe-" + token + ".php"
    path = str(Path(site.root)/name)
    args = ["/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B",
            "-c",hosting._PROBE_SCRIPT,path,token]
    hosting.run(*args, "create")
    try:
        context = ssl.create_default_context()
        for host in addresses(candidate):
            for domain in candidate["domains"]:
                with socket.create_connection((host,443),timeout=3) as raw:
                    with context.wrap_socket(raw,server_hostname=domain) as tls:
                        require(hashlib.sha256(tls.getpeercert(binary_form=True)).digest() == fingerprint,
                                "certificado servido diverge da linhagem")
                        sans = {value for kind,value in tls.getpeercert().get("subjectAltName",()) if kind=="DNS"}
                        require(sans == set(candidate["domains"]), "SANs do certificado divergem do inventario")
                        tls.sendall(("GET /"+name+" HTTP/1.1\r\nHost: "+domain+
                                     "\r\nConnection: close\r\n\r\n").encode("ascii"))
                        response = http.client.HTTPResponse(tls)
                        response.begin()
                        require(response.status==200 and response.read(128)==token.encode("ascii"),
                                "probe HTTPS/PHP divergente")
    finally:
        hosting.run(*args,"remove")


def reload_nginx():
    hosting.run("/usr/bin/systemctl","reload","nginx.service")
    # systemctl returns before replacement workers accept connections.
    time.sleep(1)


def activate(slug,*,expected_fingerprint=None,retry=False):
    require(os.geteuid() == 0, "requer root")
    SiteSpec(slug,"probe.example.net")
    fd = os.open(hosting.LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and not info.st_mode&0o022,"trava de manutencao insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        site,names,occupied,status = active(slug)
        if expected_fingerprint is not None:
            from site_publication_inventory import load as publication_load
            target,_,_=publication_load(slug)
            require(target.fingerprint==expected_fingerprint and target.site==site and list(target.names)==sorted(names),"inventario mudou apos autorizacao")
        email = contact()
        ips=hosting.read_ips();answers=hosting.dns_answers(site,names)
        candidate = plan(site,names,ips,answers,occupied,contact=email)
        old_record = read_record(hosting.STATE/(slug+".json"))
        pool = Path("/etc/php/8.4/fpm/pool.d/vps-site-"+slug+".conf")
        from site_hosting_plan import match_http_plan
        http_candidate,_=match_http_plan(site,names,ips,answers,occupied,old_record,status="active")
        pool_data=http_candidate["files"][str(pool).lstrip("/")].encode("ascii")
        require(old_record.get("files",{}).get(str(pool).lstrip("/"))==digest(pool_data),
                "pool FPM diverge do diario")
        def preflight(current):
            require(active(slug)==(site,names,occupied,status),"inventario alterado")
            hosting.verify_account(site)
            hosting.services()
            hosting.syntax()
            check_file(pool,pool_data)
            require(plan(site,names,hosting.read_ips(),hosting.dns_answers(site,names),occupied,
                         contact=contact())==current,"DNS ou contato ACME alterado")
        def issue(current):
            hosting.run(*current["command"],timeout=120,stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        result=enable(candidate,base=Path("/"),state=hosting.STATE,preflight=preflight,
                      prepare_challenge=prepare_challenge,syntax=hosting.syntax,reload_nginx=reload_nginx,
                      probe_http=probe_http,issue=issue,verify_certificate=verify_certificate,
                      probe_https=lambda c: probe_https(c,site),retry=retry)
        from site_tls_renew_hook import install_hook
        install_hook()
        from site_tls_status import publish
        publish(candidate,lineage(candidate)["cert"])
        return result
    finally:
        os.close(fd)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    if not args.confirm:
        parser.error("confirmacao administrativa obrigatoria")
    try:
        print("OK TLS:",activate(args.slug))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        sys.exit("FALHA: operacao TLS recusada ou inconclusiva; revisar diario e certificado.")


if __name__=="__main__":
    main()
