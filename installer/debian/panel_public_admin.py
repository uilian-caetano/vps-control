"""Root-only administrative proxy installer, never exposes the internal listener."""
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
import socket
import ssl
import stat
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import activate_hosting_site as hosting
import activate_hosting_tls as tls
import bind_site_inventory as inventory
from panel_public_plan import plan
from panel_public_transaction import activate
from site_acme_certificate import validate
from site_dns import lookup
from site_hosting_guard import occupied_nginx_names
from site_hosting_transaction import check_file,check_link,require
from site_specs import SiteSpec

CONFIG=Path("/etc/vps-control-panel/public-panel.json")
STATE=Path("/var/lib/vps-control-public-panel")
NGINX=Path("/etc/nginx/sites-available/vps-control-public-panel.conf")
ENABLED=Path("/etc/nginx/sites-enabled")/NGINX.name


def read_config(path=CONFIG):
    tls.root_dir(path.parent)
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and stat.S_IMODE(info.st_mode)==0o600 and 0<info.st_size<=8192,"configuracao administrativa insegura")
    value=json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value,dict) and set(value)=={"domain","port","allow_ips","allow_public","reject_standard_port"},
            "campos administrativos invalidos")
    require(type(value["allow_public"]) is bool and type(value["reject_standard_port"]) is bool
            and isinstance(value["allow_ips"],list),"politica administrativa invalida")
    return value


def names_without_managed(dump, managed):
    """Exclude exactly the known file section from nginx -T after byte verification."""
    if managed:
        markers=("# configuration file "+str(NGINX)+":","# configuration file "+str(ENABLED)+":")
        parts=re.split(r"(?m)(^# configuration file [^\n]+:\n)",dump)
        removed=0;kept=[parts[0]]
        for i in range(1,len(parts),2):
            if parts[i].strip() in markers:removed+=1
            else:kept.extend(parts[i:i+2])
        require(removed==1,"secao Nginx gerenciada ausente ou duplicada")
        dump="".join(kept)
    return occupied_nginx_names(dump)


def bound_ports():
    text=hosting.run("/usr/bin/ss","-H","-lnt",capture_output=True,text=True).stdout
    ports=set()
    for line in text.splitlines():
        fields=line.split()
        require(len(fields)>=5 and fields[3].rsplit(":",1)[-1].isdigit(),"inventario de portas invalido")
        ports.add(int(fields[3].rsplit(":",1)[-1]))
    return ports


def syntax():
    result=hosting.run("/usr/sbin/nginx","-t",capture_output=True,text=True)
    require("conflicting server name" not in result.stderr.lower(),"conflito Nginx")


def build_plan(settings,phase="new",previous=None):
    require(read_config()==settings,"configuracao administrativa alterada")
    for unit in ("nginx.service","vps-control-panel-web.service","vps-control-panel-fpm.service"):
        hosting.run("/usr/bin/systemctl","is-active","--quiet",unit)
    syntax()
    managed=phase in ("challenge","active")
    if managed:
        require(previous is not None,"plano anterior ausente")
        check_file(NGINX,previous["challenge" if phase=="challenge" else "config"].encode("ascii"))
        check_link(ENABLED,NGINX)
    else:
        require(not os.path.lexists(NGINX) and not os.path.lexists(ENABLED),"destino de proxy ocupado")
    result=hosting.run("/usr/sbin/nginx","-T",capture_output=True,text=True)
    require("conflicting server name" not in result.stderr.lower(),"conflito Nginx")
    occupied=names_without_managed(result.stdout,managed)
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        occupied.update(row[0] for row in db.execute("SELECT domain FROM site_domains"))
        occupied.update(row[0] for row in db.execute("SELECT primary_domain FROM sites"))
    ports=bound_ports()
    if phase=="active":
        require(settings["port"] in ports,"porta administrativa inativa")
        ports.remove(settings["port"])
    domain=settings["domain"]
    dns=lookup(SiteSpec("panel-public",domain),timeout=1.0)
    return plan(domain,settings["port"],hosting.read_ips(),dns,occupied,ports,
                allow_ips=settings["allow_ips"],allow_public=settings["allow_public"],
                reject_standard_port=settings["reject_standard_port"])


def prepare_challenge(candidate):
    root=Path(candidate["webroot"])
    base=Path("/var/lib/vps-control-acme")
    require(root.parent==base and root.name.startswith("panel-"),"webroot administrativo invalido")
    for path in (base,root,root/".well-known",root/".well-known/acme-challenge"):
        try:path.mkdir(mode=0o755)
        except FileExistsError:pass
        else:path.chmod(0o755)
        tls.root_dir(path)
        require(stat.S_IMODE(path.lstat().st_mode)==0o755,"webroot administrativo inseguro")


def probe_http(candidate):
    tls.probe_http({**candidate,"domains":[candidate["domain"]]})


def certificate_exists(candidate):
    domain=candidate["domain"]
    paths=(Path("/etc/letsencrypt/live")/domain,Path("/etc/letsencrypt/archive")/domain,
           Path("/etc/letsencrypt/renewal")/(domain+".conf"))
    states=[os.path.lexists(path) for path in paths]
    require(all(states) or not any(states),"linhagem administrativa incompleta")
    return all(states)


def renewal_matches(candidate):
    """An existing cert is acceptable only with the exact managed webroot."""
    path=Path("/etc/letsencrypt/renewal")/(candidate["domain"]+".conf")
    tls.root_dir(path.parent)
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and not info.st_mode&0o022 and 0<info.st_size<=32768,"renovacao administrativa insegura")
    lines=path.read_text(encoding="utf-8").splitlines()
    require(sum(line.strip()=="authenticator = webroot" for line in lines)==1,
            "certificado existente exige migracao webroot confirmada")
    marker="[[webroot_map]]"
    require(lines.count(marker)==1,"mapa de renovacao invalido")
    mapping=[]
    for line in lines[lines.index(marker)+1:]:
        line=line.strip()
        if line.startswith("["):break
        if line and not line.startswith("#"):mapping.append(line)
    require(mapping==[candidate["domain"]+" = "+candidate["webroot"]],
            "webroot de renovacao divergente")


def verify_certificate(candidate):
    domain=candidate["domain"]
    live=Path(candidate["lineage"]);archive=Path("/etc/letsencrypt/archive")/domain
    require(live==Path("/etc/letsencrypt/live")/domain,"linhagem administrativa divergente")
    for path in (live.parent,live,archive.parent,archive):tls.root_dir(path)
    files={};generation=None
    for kind in ("cert","chain","fullchain","privkey"):
        link=live/(kind+".pem");info=link.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid==0,"link de certificado inseguro")
        target=link.resolve(strict=True)
        match=re.fullmatch(kind+r"([1-9][0-9]*)\.pem",target.name)
        require(target.parent==archive and match is not None,"arquivo fora da linhagem")
        require(generation is None or generation==match.group(1),"geracoes de certificado divergentes")
        generation=match.group(1);info=target.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and not info.st_mode&0o022 and 0<info.st_size<=1024*1024,"arquivo de certificado inseguro")
        files[kind]=target
    require(files["fullchain"].read_bytes()==files["cert"].read_bytes()+files["chain"].read_bytes(),"cadeia divergente")
    validate(domain,files["cert"],files["chain"],files["privkey"])
    output=hosting.run("/usr/bin/openssl","x509","-in",str(files["cert"]),"-noout","-ext","subjectAltName",
                       capture_output=True,text=True).stdout.splitlines()
    require(len(output)>=2 and ",".join(line.strip() for line in output[1:])=="DNS:"+domain,
            "SAN administrativo deve conter somente o hostname")
    renewal_matches(candidate)
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(files["cert"].read_text("ascii"))).digest()


def issue(candidate):
    require(not certificate_exists(candidate),"certificado preexistente; emissao recusada")
    email=tls.contact()
    require(isinstance(email,str) and len(email)<=254 and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email),
            "configure contato ACME root antes da primeira emissao")
    hosting.run("/usr/bin/certbot","certonly","--webroot","-w",candidate["webroot"],
                "--cert-name",candidate["domain"],"-d",candidate["domain"],"--non-interactive",
                "--agree-tos","--email",email,"--keep-until-expiring",timeout=180,
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def probe_https(candidate,settings):
    fingerprint=verify_certificate(candidate);domain=candidate["domain"]
    context=ssl.create_default_context()
    networks=[ipaddress.ip_network(v,strict=True) for v in settings["allow_ips"]]
    for host in tls.addresses(candidate):
        permitted=settings["allow_public"] or any(ipaddress.ip_address(host) in net for net in networks)
        with socket.create_connection((host,candidate["port"]),timeout=5) as raw:
            with context.wrap_socket(raw,server_hostname=domain) as connection:
                require(hashlib.sha256(connection.getpeercert(binary_form=True)).digest()==fingerprint,
                        "certificado servido divergente")
                require({v for k,v in connection.getpeercert().get("subjectAltName",()) if k=="DNS"}=={domain},
                        "SAN administrativo divergente")
                connection.sendall(("GET /login HTTP/1.1\r\nHost: "+domain+"\r\nConnection: close\r\n\r\n").encode("ascii"))
                response=http.client.HTTPResponse(connection);response.begin()
                require(response.status==(200 if permitted else 403),"resposta do painel divergente")


def probe_previous():
    hosting.run("/usr/bin/curl","-fsS","-o","/dev/null","--cacert","/etc/vps-control-panel/tls/ca.crt",
                "https://localhost:18443/login")


def execute(settings):
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,
                "trava de manutencao insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:STATE.mkdir(mode=0o700)
        except FileExistsError:pass
        tls.root_dir(STATE)
        require(stat.S_IMODE(STATE.lstat().st_mode)==0o700,"diario administrativo nao privado")
        # Existing state is resolved only after reconstructing its canonical
        # plan from current independent settings; no arbitrary adoption.
        if os.path.lexists(STATE/"panel.json"):
            from site_hosting_tls_transaction import read_record
            from panel_public_plan import plan
            rec=read_record(STATE/"panel.json")
            require(rec.get("status")=="active","operacao anterior exige revisao")
            domain=settings["domain"]
            candidate=plan(domain,settings["port"],hosting.read_ips(),
                           lookup(SiteSpec("panel-public",domain),timeout=1.0),set(),set(),
                           allow_ips=settings["allow_ips"],allow_public=settings["allow_public"],
                           reject_standard_port=settings["reject_standard_port"])
            require(build_plan(settings,"active",candidate)==candidate,"plano ativo divergente")
        else:candidate=build_plan(settings)
        def preflight(current,phase):
            require(build_plan(settings,phase,current)==current,"inventario administrativo alterado")
        from panel_public_renew_hook import check_hook,install_hook
        check_hook()
        result=activate(candidate,base=Path("/"),state=STATE,preflight=preflight,prepare_challenge=prepare_challenge,
                        syntax=syntax,reload_nginx=tls.reload_nginx,probe_http=probe_http,
                        certificate_exists=certificate_exists,issue=issue,verify_certificate=verify_certificate,
                        probe_https=lambda c:probe_https(c,settings),probe_previous=probe_previous)
        install_hook()
        return result
    finally:os.close(fd)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("plan","activate"))
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    if os.geteuid()!=0:parser.error("requer root")
    try:
        settings=read_config()
        if args.action=="plan":
            result=build_plan(settings)
            print(json.dumps({k:result[k] for k in ("domain","port","addresses","webroot","requires_confirmation")}))
        else:
            require(args.confirm,"confirmacao root obrigatoria")
            print("OK painel publico:",execute(settings))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        sys.exit("FALHA: configuracao administrativa recusada; revise inventario e diario.")


if __name__=="__main__":
    main()
