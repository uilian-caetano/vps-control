"""Prepare a private, dependency-bounded starter app under a verified site UID."""
import argparse
from contextlib import closing
import fcntl
import os
from pathlib import Path
import stat
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import activate_hosting_site as hosting
import bind_site_inventory as inventory
from provision_site_account import read_manifest,manifest_path,verify
from site_hosting_transaction import create,require,sync_directory
from site_python import PythonSite
from site_specs import SiteSpec

ENV_ROOT=Path("/etc/vps-control-sites/python")
PACKAGES=("python3-venv","gunicorn","uvicorn")
STARTER={
    "wsgi":b"def app(environ, start_response):\n    body = b'VPS Control Python WSGI OK'\n    start_response('200 OK', [('Content-Type', 'text/plain'), ('Content-Length', str(len(body)))])\n    return [body]\n",
    "asgi":b"async def app(scope, receive, send):\n    if scope['type'] != 'http': return\n    await send({'type': 'http.response.start', 'status': 200, 'headers': [(b'content-type', b'text/plain')]})\n    await send({'type': 'http.response.body', 'body': b'VPS Control Python ASGI OK'})\n",
}
_SCRIPT="""import os,pathlib,sys,subprocess
root=pathlib.Path(sys.argv[1])
assert root.name=="app" and root.parent.name==sys.argv[2]
root.mkdir(mode=0o700)
root.chmod(0o700)
with (root/"main.py").open("xb") as stream:
    stream.write(sys.stdin.buffer.read(4096))
    os.fchmod(stream.fileno(),0o600)
subprocess.run(["/usr/bin/python3","-I","-B","-m","venv","--copies","--system-site-packages","--without-pip",str(root/".venv")],check=True,timeout=90)
"""


def site_inventory(slug):
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        row=db.execute("SELECT primary_domain,local_only,state FROM sites WHERE slug=?",(slug,)).fetchone()
        require(row is not None and row[1] in (0,1) and row[2]=="reserved","site reservado obrigatorio")
        site=SiteSpec(slug,row[0],local=bool(row[1]))
        inventory.validate_domains(db,site)
        return site


def packages():
    for package in PACKAGES:
        result=hosting.run("/usr/bin/dpkg-query","-W","-f=${db:Status-Status}",package,capture_output=True,text=True)
        require(result.stdout.strip()=="installed","prepare os componentes Python")


def secure_environment():
    parent=ENV_ROOT.parent
    for path in (parent,ENV_ROOT):
        if not os.path.lexists(path):path.mkdir(mode=0o700)
        info=path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022,
                "diretorio de ambiente inseguro")
    require(stat.S_IMODE(ENV_ROOT.lstat().st_mode)==0o700,"ambiente Python nao privado")


def prepare(slug,protocol):
    require(os.geteuid()==0,"requer root")
    require(protocol in STARTER,"protocolo invalido")
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        site=site_inventory(slug)
        app=PythonSite(site,protocol,"main:app")
        record=read_manifest(manifest_path(slug));verify(site,record)
        packages()
        root=Path(site.root).parent/"app"
        env=ENV_ROOT/(slug+".env")
        require(not os.path.lexists(root) and not os.path.lexists(env),"aplicacao ou ambiente existente; revisao")
        secure_environment()
        # Run every file/venv creation as the assigned site, not as root.
        hosting.run("/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",_SCRIPT,
                    str(root),slug,input=STARTER[protocol],timeout=120,
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for path in (root,root/".venv",root/".venv/bin"):
            i=path.lstat()
            require(stat.S_ISDIR(i.st_mode) and i.st_uid==record["uid"] and not i.st_mode&0o022,
                    "diretorio da aplicacao divergente")
        interpreter=root/".venv/bin/python3"
        i=interpreter.lstat()
        require(stat.S_ISREG(i.st_mode) and i.st_uid==record["uid"] and i.st_nlink==1 and not i.st_mode&0o022,
                "interpretador preparado divergente")
        create(env,("VPS_SITE_DATA="+site.data_root+"\n").encode("ascii"),0o600)
        sync_directory(ENV_ROOT)
        # No service, Nginx, DNS, or external pip operation is performed.
        return app
    finally:os.close(fd)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("protocol",choices=tuple(STARTER))
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    if not args.confirm:parser.error("confirmacao root obrigatoria")
    try:
        result=prepare(args.slug,args.protocol)
        print("OK ambiente Python preparado",result.name)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        sys.exit("FALHA: preparo recusado; preserve aplicacao parcial para revisao.")


if __name__=="__main__":
    main()
