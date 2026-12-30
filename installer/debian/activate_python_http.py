"""Root adapter for a persisted prepared Python app, HTTP only.

No queue/UI entry point yet. No PHP reload or pool changes, no DNS writes.
"""
import argparse
from contextlib import closing
import fcntl
import http.client
import ipaddress
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import activate_hosting_site as hosting
import bind_site_inventory as inventory
from site_publication_inventory import load,snapshot
from site_python_runtime import app_for,verify_live,STATE as RUNTIME_STATE
from site_hosting_transaction import require,directory
from site_hosting_tls_transaction import read_record
from site_python_http_transaction import activate
from site_python_publication import plan
from site_python_starter import probe_identity
from site_hosting_guard import occupied_nginx_names,wait_http_probe
from provision_site_account import state_lock
from hosting_runtime import available_memory,mixed_capacity


def verify_runtime(target):
    directory(RUNTIME_STATE,private=True)
    return verify_live(target,read_record(RUNTIME_STATE/(target.site.slug+".json")))


def transition(slug,fingerprint,action):
    """Only the panel UID changes SQLite, exact persisted identity required."""
    require(os.geteuid()==pwd.getpwnam(inventory.PANEL).pw_uid,"conta do painel obrigatoria")
    require(action in {"activate","restore"} and re.fullmatch("[0-9a-f]{64}",fingerprint),"transicao invalida")
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            target,current,_=snapshot(db,slug)
            require(app_for(target) and not target.site.local and target.fingerprint==fingerprint,
                    "inventario Python alterado")
            previous,next_state=("reserved","active") if action=="activate" else ("active","reserved")
            if action=="restore" and current==next_state:return
            result=db.execute("UPDATE sites SET state=? WHERE id=? AND state=? AND runtime=?",
                              (next_state,target.id,previous,target.runtime))
            require(result.rowcount==1,"estado Python alterado")


def set_state(target,action):
    hosting.run("/usr/sbin/runuser","-u",inventory.PANEL,"--","/usr/bin/python3","-I","-B",
                str(Path(__file__).resolve()),"transition",target.site.slug,target.fingerprint,action)


def syntax():
    checked=hosting.run("/usr/sbin/nginx","-t",capture_output=True,text=True)
    require("conflicting server name" not in checked.stderr.lower(),"conflito Nginx")


def reload_nginx():
    hosting.run("/usr/bin/systemctl","reload","nginx.service")


def conflict(target):
    dump=hosting.run("/usr/sbin/nginx","-T",capture_output=True,text=True)
    require("conflicting server name" not in dump.stderr.lower(),"conflito Nginx preexistente")
    require(not set(target.names)&occupied_nginx_names(dump.stdout),"dominio ja configurado no Nginx")


def probe_socket(app,name,marker):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
        peer.settimeout(10)
        peer.connect(app.socket)
        peer.sendall(("GET /"+name+" HTTP/1.0\r\nHost: "+app.site.domain+"\r\nConnection: close\r\n\r\n").encode("ascii"))
        response=http.client.HTTPResponse(peer)
        try:
            response.begin()
            require(response.status==200 and response.read(len(marker)+1)==marker.encode("ascii"),
                    "probe socket Python divergente")
        finally:response.close()


def probe_public(target,candidate):
    app=app_for(target)
    name,marker=probe_identity(target.fingerprint)
    probe_socket(app,name,marker)
    families={ipaddress.ip_address(value).version for value in candidate["addresses"]}
    hosts=(["127.0.0.1"] if 4 in families else [])+(["::1"] if 6 in families else [])
    deadline=time.monotonic()+12
    for host in hosts:
        for domain in target.names:wait_http_probe(host,domain,name,marker,deadline)
    verify_runtime(target)
    hosting.services()


def enable(slug,fingerprint,*,confirm=False,retry=False):
    require(confirm is True and type(retry) is bool and os.geteuid()==0
            and re.fullmatch("[0-9a-f]{64}",fingerprint),"confirmacao root obrigatoria")
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    account=None
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                and not info.st_mode&0o022,"trava de manutencao insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        account=state_lock()
        target,current,occupied=load(slug)
        app=app_for(target)
        require(current=="reserved" and not target.site.local and target.fingerprint==fingerprint,
                "site Python publico reservado obrigatorio")
        from activate_hosting_tls import contact
        ips=hosting.read_ips();answers=hosting.dns_answers(target.site,list(target.names));email=contact()
        def preflight(candidate):
            require(load(slug)==(target,current,occupied),"inventario Python alterado")
            verify_runtime(target)
            hosting.services();syntax();conflict(target)
            workers,limits,optional=hosting.hosting_capacity_budget(ips)
            # This already-configured socket is counted in limits. Recheck
            # capacity without charging the same runtime twice.
            require(app.memory in limits,"runtime Python ausente do orcamento")
            mixed_capacity(available_memory(),workers,limits,optional_mib=optional)
            require(plan(app,list(target.names),hosting.read_ips(),
                         hosting.dns_answers(target.site,list(target.names)),occupied,
                         contact=contact())==candidate,"DNS/IP/contato alterado")
        return activate(target,ips,answers,occupied,base=Path("/"),state=hosting.STATE,
                        preflight=preflight,syntax=syntax,reload_nginx=reload_nginx,
                        probe=lambda c:probe_public(target,c),
                        mark_active=lambda _:set_state(target,"activate"),
                        restore_reserved=lambda _:set_state(target,"restore"),
                        probe_previous=hosting.services,contact=email,retry=retry)
    finally:
        if account is not None:os.close(account)
        os.close(fd)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=("activate","transition"))
    parser.add_argument("slug");parser.add_argument("fingerprint")
    parser.add_argument("action",nargs="?")
    parser.add_argument("--confirm",action="store_true");parser.add_argument("--retry",action="store_true")
    args=parser.parse_args()
    if args.operation=="transition":
        require(not args.confirm and not args.retry and args.action is not None,"argumentos invalidos")
        transition(args.slug,args.fingerprint,args.action)
    else:
        require(args.action is None,"argumentos invalidos")
        enable(args.slug,args.fingerprint,confirm=args.confirm,retry=args.retry)


if __name__=="__main__":
    try:main()
    except (OSError,RuntimeError,ValueError):sys.exit("FALHA: HTTP Python recusado; revisar estado.")
