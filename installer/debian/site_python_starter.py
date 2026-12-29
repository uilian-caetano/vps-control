"""Self-contained starter response and per-inventory nonsecret probe route."""
import hashlib
import re

BASE = {"wsgi": b"VPS Control Python WSGI OK", "asgi": b"VPS Control Python ASGI OK"}


def probe_identity(fingerprint):
    if not isinstance(fingerprint,str) or not re.fullmatch(r"[0-9a-f]{64}",fingerprint):
        raise ValueError("fingerprint Python invalido")
    marker=hashlib.sha256(("vps-python-starter-v1:"+fingerprint).encode("ascii")).hexdigest()
    return "vps-control-probe-"+marker[:32],marker


def starter(protocol,fingerprint):
    if protocol not in BASE:raise ValueError("protocolo invalido")
    name,marker=probe_identity(fingerprint)
    path="/"+name
    if protocol=="wsgi":
        return (f"def app(environ, start_response):\n"
                f"    body = {marker.encode('ascii')!r} if environ.get('PATH_INFO') == {path!r} else {BASE[protocol]!r}\n"
                "    start_response('200 OK', [('Content-Type', 'text/plain'), ('Content-Length', str(len(body)))])\n"
                "    return [body]\n").encode("ascii")
    return ("async def app(scope, receive, send):\n"
            "    if scope['type'] != 'http': return\n"
            f"    body = {marker.encode('ascii')!r} if scope.get('path') == {path!r} else {BASE[protocol]!r}\n"
            "    await send({'type': 'http.response.start', 'status': 200, 'headers': [(b'content-type', b'text/plain')]})\n"
            "    await send({'type': 'http.response.body', 'body': body})\n").encode("ascii")
