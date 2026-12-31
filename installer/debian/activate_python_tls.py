"""Python-specific HTTPS adapter and renewal proof.

Uses the same root-owned Certbot lineage and TLS journal transaction, but
verifies the Python HTTP fingerprint and never writes a PHP pool. The
renewal probe uses a root ACME nonce, independent of user app contents.
No worker/UI entry point in this revision.
"""
import argparse
import fcntl
import hashlib
import http.client
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import stat
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import activate_hosting_site as hosting
import activate_hosting_tls as tls
from activate_python_http import verify_runtime,syntax
from site_publication_inventory import load
from site_python_runtime import app_for,check_record,STATE as RUNTIME_STATE,UNITS
from site_python_publication import plan
from site_python_http_transaction import record_for,verify_http
from site_hosting_transaction import require,check_link,check_file,create,directory
from site_hosting_tls_transaction import enable,read_record,tls_record_for
from site_python_starter import probe_identity
from provision_site_account import state_lock


def verify_identity(target,candidate,*,live=True):
    expected=record_for(target,candidate,"active")
    require(read_record(hosting.STATE/(target.site.slug+".json"))==expected,
            "diario HTTP Python divergente")
    path=Path("/")/candidate["nginx_file"]
    check_link(Path("/")/expected["enabled"],path)
    require(type(live) is bool,"prova de runtime invalida")
    if live:
        verify_runtime(target)
    else:
        # Certificate renewal must remain possible even when the user's app
        # is stopped or broken. Prove ownership without running or reading
        # the mutable user app or requiring its process/socket to be healthy.
        directory(RUNTIME_STATE,private=True);directory(UNITS)
        record=read_record(RUNTIME_STATE/(target.site.slug+".json"))
        check_record(target,record)
        for name,body in record["units"].items():check_file(UNITS/name,body.encode("ascii"))
        from provision_site_account import manifest_path,read_manifest,verify
        verify(target.site,read_manifest(manifest_path(target.site.slug)))


def probe_https_path(candidate,path,expected,fingerprint):
    require(isinstance(expected,bytes) and 0<len(expected)<=128 and path.startswith("/")
            and "\r" not in path and "\n" not in path,"probe TLS invalido")
    context=ssl.create_default_context()
    for host in tls.addresses(candidate):
        for domain in candidate["domains"]:
            with socket.create_connection((host,443),timeout=3) as raw:
                with context.wrap_socket(raw,server_hostname=domain) as peer:
                    require(hashlib.sha256(peer.getpeercert(binary_form=True)).digest()==fingerprint,
                            "certificado servido diverge da linhagem")
                    sans={value for kind,value in peer.getpeercert().get("subjectAltName",()) if kind=="DNS"}
                    require(sans==set(candidate["domains"]),"SANs TLS divergentes")
                    peer.sendall(("GET "+path+" HTTP/1.1\r\nHost: "+domain+"\r\nConnection: close\r\n\r\n").encode("ascii"))
                    response=http.client.HTTPResponse(peer)
                    try:
                        response.begin()
                        require(response.status==200 and response.read(len(expected)+1)==expected,
                                "resposta HTTPS Python divergente")
                    finally:response.close()


def probe_redirect(candidate):
    for host in tls.addresses(candidate):
        for domain in candidate["domains"]:
            connection=http.client.HTTPConnection(host,80,timeout=3)
            try:
                connection.request("GET","/vps-control-redirect-check?probe=1",headers={"Host":domain})
                response=connection.getresponse()
                require(response.status==308 and response.getheader("Location")==
                        "https://"+domain+"/vps-control-redirect-check?probe=1","redirect HTTPS divergente")
            finally:connection.close()


def probe_https(candidate,target,*,initial=False):
    """Cert+root-owned challenge for every alias; initial starter as well."""
    require(type(initial) is bool,"probe inicial invalido")
    fingerprint=tls.verify_certificate(candidate)
    # No user-controlled files are touched. A root-only challenge proof
    # survives app replacement safely, so renewal does not require a starter.
    tls.prepare_challenge(candidate)
    token=secrets.token_hex(24);path=Path(candidate["webroot"])/".well-known/acme-challenge"/token
    create(path,token.encode("ascii"),0o644)
    try:
        probe_https_path(candidate,"/.well-known/acme-challenge/"+token,token.encode("ascii"),fingerprint)
    finally:
        path.unlink()
    tls.probe_http(candidate);probe_redirect(candidate)
    if initial:
        name,marker=probe_identity(target.fingerprint)
        probe_https_path(candidate,"/"+name,marker.encode("ascii"),fingerprint)


def issue(candidate):
    hosting.run(*candidate["command"],timeout=120,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def activate(slug,fingerprint,*,confirm=False,retry=False):
    require(confirm is True and type(retry) is bool and os.geteuid()==0
            and re.fullmatch("[0-9a-f]{64}",fingerprint),"confirmacao root obrigatoria")
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);account=None
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and not info.st_mode&0o022,"trava de manutencao insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        account=state_lock()
        target,status,occupied=load(slug);app=app_for(target)
        require(status=="active" and not target.site.local and target.fingerprint==fingerprint,
                "site Python publico ativo obrigatorio")
        ips=hosting.read_ips();answers=hosting.dns_answers(target.site,list(target.names))
        candidate=plan(app,list(target.names),ips,answers,occupied,contact=tls.contact())
        def preflight(current):
            require(load(slug)==(target,status,occupied),"inventario Python alterado")
            verify_identity(target,current)
            hosting.services();syntax()
            require(plan(app,list(target.names),hosting.read_ips(),
                         hosting.dns_answers(target.site,list(target.names)),occupied,
                         contact=tls.contact())==current,"DNS/IP/contato alterado")
        result=enable(candidate,base=Path("/"),state=hosting.STATE,preflight=preflight,
                      prepare_challenge=tls.prepare_challenge,syntax=syntax,reload_nginx=tls.reload_nginx,
                      probe_http=tls.probe_http,issue=issue,verify_certificate=tls.verify_certificate,
                      probe_https=lambda c:probe_https(c,target,initial=True),retry=retry)
        from site_tls_renew_hook import install_hook
        install_hook()
        from site_tls_status import publish
        publish(candidate,tls.lineage(candidate)["cert"])
        return result
    finally:
        if account is not None:os.close(account)
        os.close(fd)


def renew_locked(target,status,occupied,lineage,domains):
    """Existing deploy hook calls under maintenance lock; prove exact site."""
    require(os.geteuid()==0 and status=="active" and not target.site.local,"site Python ativo obrigatorio")
    account=state_lock()
    try:
        require(load(target.site.slug)==(target,status,occupied),"inventario Python alterado")
        app=app_for(target);ips=hosting.read_ips()
        candidate=plan(app,list(target.names),ips,hosting.dns_answers(target.site,list(target.names)),
                       occupied,contact=tls.contact())
        require(isinstance(domains,str) and len(domains)<=2530 and set(domains.split())==set(target.names)
                and lineage==candidate["lineage"],"inventario de renovacao divergente")
        require(read_record(hosting.STATE/("tls-"+target.site.slug+".json"))==tls_record_for(candidate,"active"),
                "diario TLS Python divergente")
        verify_identity(target,candidate,live=False)
        verify_http(target,candidate,base=Path("/"),state=hosting.STATE,tls=True)
        tls.verify_certificate(candidate);hosting.services();syntax();tls.reload_nginx()
        probe_https(candidate,target)
        from site_tls_status import publish
        publish(candidate,tls.lineage(candidate)["cert"])
        return "renewed"
    finally:os.close(account)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("slug");parser.add_argument("fingerprint")
    parser.add_argument("--confirm",action="store_true");parser.add_argument("--retry",action="store_true")
    args=parser.parse_args()
    try:print("OK TLS Python:",activate(args.slug,args.fingerprint,confirm=args.confirm,retry=args.retry))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        sys.exit("FALHA: TLS Python recusado; revisar diario e certificado.")
