"""Consume Python activation requests for previously registered installations."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

QUEUE=Path("/var/lib/vps-control-agent-jobs")
REGISTRY=Path("/var/lib/vps-control-python")
UNITS=Path("/etc/systemd/system")


def activate(slug):
    if not isinstance(slug,str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,18}[a-z0-9]",slug):
        raise ValueError("site inválido")
    root=REGISTRY.lstat()
    if not stat.S_ISDIR(root.st_mode) or root.st_uid or root.st_mode & 0o077:
        raise ValueError("registro inseguro")
    manifest=REGISTRY/(slug+".json")
    info=manifest.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_nlink!=1 or info.st_mode & 0o077:
        raise ValueError("manifesto inseguro")
    record=json.loads(manifest.read_text())
    name="vps-python-"+slug
    definitions=record["units"]
    if record["phase"]!="active" or set(definitions)!={name+".socket",name+".service"}:
        raise ValueError("implantação incompleta")
    info=UNITS.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise ValueError("diretório de unidades inseguro")
    for unit,content in definitions.items():
        path=UNITS/unit
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_nlink!=1 or info.st_mode & 0o022:
            raise ValueError("unidade insegura")
        if path.read_text()!=content:
            raise ValueError("unidade alterada")
    subprocess.run(["/usr/bin/systemctl","start",name+".socket",name+".service"],check=True,timeout=20)
    subprocess.run(["/usr/bin/systemctl","is-active","--quiet",name+".service"],check=True,timeout=5)


def main():
    import pwd
    uid=pwd.getpwnam("vps-control-agent").pw_uid
    if not QUEUE.exists():
        return
    info=QUEUE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=uid or info.st_mode & 0o077:
        raise ValueError("fila inválida")
    for path in list(QUEUE.glob("*.request"))[:10]:
        try:
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd) as source:
                info=os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid!=uid or info.st_size>100:
                    raise ValueError("pedido inválido")
                slug=source.read(100).strip()
            activate(slug)
            outcome="active"
            print("activation success",path.stem,flush=True)
        except Exception:
            outcome="failed"
            print("activation failed",path.stem,flush=True)
        finally:
            if re.fullmatch(r"[0-9a-f-]{36}",path.stem):
                try:
                    fd=os.open(QUEUE/(path.stem+".result"),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                except FileExistsError:
                    path.unlink(missing_ok=True)
                    continue
                with os.fdopen(fd,"w") as result:
                    os.fchown(result.fileno(),uid,-1)
                    result.write(outcome)
            path.unlink(missing_ok=True)


if __name__=="__main__":
    main()
