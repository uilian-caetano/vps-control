"""Install a prepared Python application as a dedicated systemd socket service."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_python import PythonSite, SiteSpec


UNITS=Path("/etc/systemd/system")
STATE=Path("/var/lib/vps-control-python")


def run(*args):
    return subprocess.run(args,check=True,capture_output=True,text=True,timeout=30)


def require(ok,message):
    if not ok:
        raise RuntimeError(message)


def regular(path,uid):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_nlink==1
            and not info.st_mode & 0o022,"arquivo ou permissões divergentes")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(app):
    from provision_site_account import read_manifest, manifest_path, verify
    record=read_manifest(manifest_path(app.site.slug))
    verify(app.site,record)
    root=Path("/srv/vps-control/sites")/app.site.slug/"app"
    for path in (root,root/".venv",root/".venv/bin"):
        info=path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid==record["uid"] and not info.st_mode & 0o022,
                "diretório da aplicação divergente")
    require(Path(app.command()[0]) == root/".venv/bin/python3", "interpretador divergente")
    regular(Path(app.command()[0]),record["uid"])
    env=Path("/etc/vps-control-sites/python")/(app.site.slug+".env")
    regular(env,0)
    require(stat.S_IMODE(env.stat().st_mode)==0o600,"ambiente deve ser privado")
    definitions={name:text for name,text in app.render().items() if not name.endswith(".conf")}
    require(not any(os.path.lexists(UNITS/name) for name in definitions),"unidade existente")
    require(not os.path.lexists(app.socket),"socket existente")
    for name in definitions:
        require(run("/usr/bin/systemctl","show","-p","LoadState","--value",name).stdout.strip()=="not-found",
                "unidade carregada")
    STATE.mkdir(mode=0o700,exist_ok=True)
    info=STATE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and stat.S_IMODE(info.st_mode)==0o700,"estado inseguro")
    manifest=STATE/(app.site.slug+".json")
    with manifest.open("x") as output:
        json.dump({"phase":"preparing","units":definitions},output)
    written=[]
    try:
        for name,text in definitions.items():
            path=UNITS/name
            with path.open("x") as output:
                output.write(text)
            path.chmod(0o644)
            written.append(path)
        run("/usr/bin/systemd-analyze","verify",*(str(path) for path in written))
        run("/usr/bin/systemctl","daemon-reload")
        run("/usr/bin/systemctl","enable","--now",app.name+".socket")
        probe(app)
        manifest.write_text(json.dumps({"phase":"active","units":definitions}))
    except BaseException:
        run("/usr/bin/systemctl","disable","--now",app.name+".socket")
        run("/usr/bin/systemctl","stop",app.name+".service")
        for path in written:
            require(regular(path,0)==hashlib.sha256(definitions[path.name].encode()).hexdigest(),"unidade alterada")
            path.unlink()
        run("/usr/bin/systemctl","daemon-reload")
        manifest.unlink()
        raise


def probe(app):
    import socket
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
        client.settimeout(10)
        client.connect(app.socket)
        client.sendall(("GET / HTTP/1.0\r\nHost: "+app.site.domain+"\r\n\r\n").encode())
        with client.makefile("rb") as response:
            line=response.readline(512)
            require(line.startswith((b"HTTP/1.0 200 ",b"HTTP/1.1 200 ")),"health check exige HTTP 200 em /")


def main():
    from provision_site_account import read_manifest, manifest_path, state_lock
    parser=argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("protocol",choices=("wsgi","asgi"))
    parser.add_argument("entry")
    args=parser.parse_args()
    require(os.geteuid()==0 and sys.stdin.isatty(),"terminal root obrigatório")
    require(Path("/proc/1/comm").read_text().strip()=="systemd","systemd necessário")
    from site_specs import _SLUG
    require(bool(_SLUG.fullmatch(args.slug)),"site inválido")
    record=read_manifest(manifest_path(args.slug))
    app=PythonSite(SiteSpec(args.slug,record["domain"],local=True),args.protocol,args.entry)
    print("Ativar aplicação preparada no socket",app.socket,"com 192 MiB e 50% de CPU.")
    print("Requer ambiente virtual, código e arquivo de ambiente preparados. Proxy Nginx separado.")
    require(input("Digite ATIVAR para continuar: ")=="ATIVAR","cancelado")
    os.umask(0o077)
    lock=state_lock()
    try:
        install(app)
    finally:
        os.close(lock)
    print("OK aplicação respondeu HTTP 200 sob serviço dedicado.")


if __name__=="__main__":
    main()
