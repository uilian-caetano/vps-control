"""Debian CI only, inherited socket fixture with a dedicated site identity."""
from pathlib import Path
import os
import hashlib,json,http.client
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
from site_python_inline_deploy import archive
from site_python_starter import probe_identity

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
    def candidate(action,job,payload=b"",*,protocol=None,fingerprint=None):
        args=["/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B",
              str(Path(__file__).resolve().parents[2]/"installer/debian/site_python_candidate_cli.py"),
              action,site.slug,job]
        if protocol:args+=["--protocol",protocol,"--fingerprint",fingerprint]
        return json.loads(subprocess.run(args,input=payload,capture_output=True,check=True,timeout=30).stdout)

    def response(directory,protocol,entry,paths):
        root=Path(directory)
        app=PythonSite(site,protocol,entry)
        conf=root/"nginx.conf";conf.write_text("events {} http {"+app.render()[app.name+".conf"]+"}")
        subprocess.run(["/usr/sbin/nginx","-t","-p",directory,"-c",str(conf)],check=True)
        path=str(root/(protocol+".sock"))
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as endpoint:
            endpoint.bind(path);endpoint.listen(8)
            args=[sys.executable,"-I","-c",
                  "import os,sys;os.dup2(int(sys.argv[1]),3,inheritable=True);os.set_inheritable(3,True);os.execvp(sys.argv[2],sys.argv[2:])",
                  str(endpoint.fileno()),*app.command()]
            proc=subprocess.Popen(args,cwd=app_root,user=user.pw_uid,group=user.pw_gid,extra_groups=[],
                                  pass_fds=(endpoint.fileno(),),env={"PATH":"/usr/bin:/bin","PYTHONDONTWRITEBYTECODE":"1"})
            try:
                for resource,expected in paths:
                    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                        client.settimeout(8);client.connect(path)
                        client.sendall(("GET "+resource+" HTTP/1.0\r\nHost: fase4a.test\r\nConnection: close\r\n\r\n").encode("ascii"))
                        reply=http.client.HTTPResponse(client);reply.begin()
                        if reply.status!=200 or reply.read(len(expected)+1)!=expected:
                            raise RuntimeError("resposta ou UID divergente")
                        reply.close()
            finally:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        Path(path).unlink(missing_ok=True)

    with tempfile.TemporaryDirectory(dir="/run") as directory:
        Path(directory).chmod(0o755)
        fingerprint="a"*64
        probe_name,marker=probe_identity(fingerprint)
        sentinel=data_root/"deployment-data.txt"
        subprocess.run(["/usr/sbin/runuser","-u",site.user,"--","/usr/bin/python3","-I","-B","-c",
                        "from pathlib import Path;import sys;Path(sys.argv[1]).write_bytes(b'preservar')",str(sentinel)],check=True)
        for index,protocol in enumerate(("wsgi","asgi")):
            original=[("/health",str(user.pw_uid).encode())]
            response(directory,protocol,"main:"+protocol,original)
            source=(b"import os\ndef app(environ,start_response):\n    start_response('200 OK',[('Content-Type','text/plain')])\n    return [b'candidate:'+str(os.getuid()).encode()]\n"
                    if protocol=="wsgi" else
                    b"import os\nasync def app(scope,receive,send):\n    if scope['type']!='http': return\n    await send({'type':'http.response.start','status':200,'headers':[]})\n    await send({'type':'http.response.body','body':b'candidate:'+str(os.getuid()).encode()})\n")
            job=f"{index+1:032x}"
            raw=archive(source,hashlib.sha256(source).hexdigest())
            candidate("stage",job,raw,protocol=protocol,fingerprint=fingerprint)
            proof=candidate("snapshot",job)
            payload=json.dumps(proof,separators=(",",":")).encode("ascii")
            # Only the dedicated UID may swap code. Before switch the venv,
            # persistent data and original app remain unchanged.
            if candidate("live",job)!=proof["previous"]:raise RuntimeError("original digest mismatch")
            candidate("switch",job,payload)
            if candidate("live",job)!=proof["candidate"]:raise RuntimeError("candidate digest mismatch")
            response(directory,protocol,"main:app",[("/",b"candidate:"+str(user.pw_uid).encode()),("/"+probe_name,marker.encode("ascii"))])
            candidate("restore",job,payload)
            if candidate("live",job)!=proof["previous"]:raise RuntimeError("rollback digest mismatch")
            response(directory,protocol,"main:"+protocol,original)
            if sentinel.read_bytes()!=b"preservar":raise RuntimeError("persistent data altered")
            print("OK",protocol,"upload privado, UID real, resposta, probe e rollback do codigo")
        sentinel.unlink()

finally:
    # CI only; remove solely the new private fixture so the reserved account
    # can be rolled back by the existing disposable account smoke test.
    if app_root.is_dir() and not app_root.is_symlink():
        shutil.rmtree(app_root)
    if data_root.is_dir() and not data_root.is_symlink():
        (data_root/"deployment-data.txt").unlink(missing_ok=True)
        data_root.rmdir()
