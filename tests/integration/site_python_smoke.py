"""Debian CI only, inherited socket fixture with a dedicated site identity."""
from pathlib import Path
import os
import pwd
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_python import PythonSite, SiteSpec

if os.environ.get("VPS_CONTROL_CI_DISPOSABLE") != "1" or os.geteuid():
    raise SystemExit("Somente CI descartável")

site = SiteSpec("fase4a","fase4a.test",local=True)
user = pwd.getpwnam(site.user)
if not user.pw_uid or not user.pw_gid:
    raise SystemExit("conta inválida")

fixture = """
import os
def wsgi(environ,start_response):
    start_response('200 OK',[('Content-Type','text/plain')])
    return [str(os.getuid()).encode()]

async def asgi(scope,receive,send):
    if scope['type'] != 'http':
        raise RuntimeError('lifespan unsupported')
    await send({'type':'http.response.start','status':200,'headers':[]})
    await send({'type':'http.response.body','body':str(os.getuid()).encode()})
"""

with tempfile.TemporaryDirectory(dir="/run") as directory:
    root = Path(directory)
    root.chmod(0o755)
    (root/"sample.py").write_text(fixture)
    (root/"sample.py").chmod(0o644)
    for protocol in ("wsgi", "asgi"):
        app = PythonSite(site,protocol,"sample:"+protocol)
        conf = root/"nginx.conf"
        conf.write_text("events {} http {"+app.render()[app.name+".conf"]+"}")
        subprocess.run(["/usr/sbin/nginx","-t","-p",directory,"-c",str(conf)],check=True)
        path = str(root/(protocol+".sock"))
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as endpoint:
            endpoint.bind(path)
            endpoint.listen(8)
            args = [sys.executable,"-I","-c",
                    "import os,sys;os.dup2(int(sys.argv[1]),3,inheritable=True);os.set_inheritable(3,True);os.execvp(sys.argv[2],sys.argv[2:])",
                    str(endpoint.fileno()),*app.command()]
            proc = subprocess.Popen(args,cwd=root,user=user.pw_uid,group=user.pw_gid,extra_groups=[],
                                    pass_fds=(endpoint.fileno(),),env={"PATH":"/usr/bin:/bin","PYTHONDONTWRITEBYTECODE":"1"})
            try:
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                    client.settimeout(8)
                    client.connect(path)
                    client.sendall(b"GET /health HTTP/1.0\r\nHost: fase4a.test\r\nConnection: close\r\n\r\n")
                    reply = client.makefile("rb").read(4096)
                    if b" 200 " not in reply or not reply.endswith(str(user.pw_uid).encode()):
                        raise RuntimeError("resposta ou UID divergente")
                    print("OK",protocol,"socket Unix e UID dedicado")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
