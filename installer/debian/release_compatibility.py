"""Read-only proof that active and rollback code share a capability floor.

A build label alone is not sufficient: compare both root-owned application
trees to their release manifests and the exact rollback pointer. Callers
hold the panel maintenance lock for consequential changes.
"""
import json,os,stat
from pathlib import Path
from site_hosting_transaction import require,directory
from panel_release import build,tree

APP=Path("/opt/vps-control-panel")
HISTORY=APP.parent/".vps-control-releases"
MANIFEST=Path("/etc/vps-control-panel/release.json")


def root_json(path,limit=4*1024*1024):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1
                and not info.st_mode&0o022 and 0<info.st_size<=limit,"manifesto release inseguro")
        with os.fdopen(fd,"rb",closefd=False) as source:raw=source.read(limit+1)
        require(len(raw)==info.st_size,"manifesto release alterado")
    finally:os.close(fd)
    value=json.loads(raw);require(isinstance(value,dict),"manifesto release invalido")
    return value


def compatible_pair(minimum,*,app=APP,history=HISTORY,manifest=MANIFEST):
    require(type(minimum) is int and minimum>0,"capacidade invalida")
    app,history,manifest=map(Path,(app,history,manifest))
    directory(app);directory(history,private=True);directory(manifest.parent)
    current=root_json(manifest)
    require(set(current)=={"app","units"} and tree(app)==current["app"],"release ativa divergente")
    marker=root_json(history/"rollback.json")
    require(set(marker)=={"current","backup"} and marker["current"]==current
            and isinstance(marker["backup"],str) and Path(marker["backup"]).name==marker["backup"]
            and marker["backup"] not in {"",".",".."},"referencia rollback divergente")
    previous=history/marker["backup"];directory(previous,private=True)
    saved=root_json(previous/"previous.json")
    require(set(saved)=={"app","units"} and tree(previous/"app")==saved["app"],"release rollback divergente")
    now,prior=build(app),build(previous/"app")
    require(now>prior>=minimum,"duas releases compativeis obrigatorias")
    return {"active":now,"rollback":prior}
