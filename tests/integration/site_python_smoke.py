"""Debian CI only, inherited socket fixture with a dedicated site identity."""
from pathlib import Path
import os
import pwd
import shutil
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_python import PythonSite, SiteSpec
from prepare_python_site import _SCRIPT
from provision_site_account import read_manifest, manifest_path, verify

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

verify(site, read_manifest(manifest_path(site.slug)))
app_root = Path(site.root).parent / "app"
data_root=Path(site.data_root)
if os.path.lexists(app_root):
    raise RuntimeError("fixture privada ja existe")
if os.path.lexists(data_root):
    raise RuntimeError("fixture de dados ja existe")
try:
    subprocess.run(["/usr/sbin/runuser", "-u", site.user, "--", "/usr/bin/python3", "-I", "-B", "-c", _SCRIPT,
                    str(app_root), site.slug], input=fixture.encode(), check=True, timeout=120)
    from site_python_runtime import verify_data
    verify_data(data_root,user.pw_uid)
    with tempfile.TemporaryDirectory(dir="/run") as directory:
        root = Path(directory)
        root.chmod(0o755)
        for protocol in ("wsgi", "asgi"):
            app = PythonSite(site,protocol,"main:"+protocol)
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
                proc = subprocess.Popen(args,cwd=app_root,user=user.pw_uid,group=user.pw_gid,extra_groups=[],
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
finally:
    # CI only; remove solely the new private fixture so the reserved account
    # can be rolled back by the existing disposable account smoke test.
    if app_root.is_dir() and not app_root.is_symlink():
        shutil.rmtree(app_root)
    if data_root.is_dir() and not data_root.is_symlink():
        data_root.rmdir()
