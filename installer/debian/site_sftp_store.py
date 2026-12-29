"""Protected SFTP registry and exact private staged configuration.

No sshd start, host key, public listener, bind mount or system-wide write.
A privileged lifecycle adapter must verify site inventory/account ownership,
mounts and daemon syntax before installing a staged projection. All production
paths must be root-owned; tests use a private directory with current UID.
"""
import json,os,stat
from pathlib import Path
from site_sftp_registry import validate,render
from site_hosting_transaction import directory,require,lock,create,journal,sync_directory

REGISTRY="registry.json"
LIMIT=128*1024


def read_bytes(path,mode,limit=LIMIT):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==mode and info.st_size<=limit,"arquivo SFTP inseguro")
        value=stream.read(limit+1);require(len(value)<=limit,"arquivo SFTP grande")
        return value


def read_registry(state):
    state=Path(state);directory(state,private=True);path=state/REGISTRY
    if not os.path.lexists(path):return []
    data=json.loads(read_bytes(path,0o600))
    require(isinstance(data,dict) and set(data)=={"version","records"} and type(data["version"]) is int and data["version"]==1,"registro SFTP invalido")
    result=validate(data["records"]);require(result==data["records"],"registro SFTP nao canonico")
    return result


def commit_registry(state,expected,updated):
    """Compare-and-swap; commit only after independently verified lifecycle."""
    state=Path(state);directory(state,private=True);expected=validate(expected);updated=validate(updated)
    with lock(state):
        require(read_registry(state)==expected,"inventario mudou; revise antes de repetir")
        path=state/REGISTRY
        journal(path,{"version":1,"records":updated},initial=not os.path.lexists(path))
        require(read_registry(state)==updated,"registro SFTP divergente")
    return updated


def projection(records):
    """Canonical relative paths and modes; no external paths from clients."""
    plan=render(records)
    if plan is None:return {}
    files={"sshd_config":(plan["config"].encode(),0o600),"units/vps-control-sftp.service":(plan["unit"].encode(),0o644)}
    for user,key in plan["keys"].items():files["keys/"+user]=(key.encode(),0o644)
    for name,unit in plan["mounts"].items():files["units/"+name]=(unit.encode(),0o644)
    return files


def stage_projection(path,records):
    path=Path(path);directory(path.parent,private=True);files=projection(records)
    path.mkdir(mode=0o700);path.chmod(0o700);directory(path,private=True)
    if files:
        for name in ("keys","units"):
            folder=path/name;folder.mkdir(mode=0o700);folder.chmod(0o700)
        for name,(body,mode) in files.items():create(path/name,body,mode)
        for name in ("keys","units"):sync_directory(path/name)
    sync_directory(path);sync_directory(path.parent)
    verify_projection(path,records)
    return files


def verify_projection(path,records):
    path=Path(path);directory(path,private=True);files=projection(records)
    expected_dirs={"keys","units"} if files else set()
    require({part.name for part in path.iterdir()}==expected_dirs|({"sshd_config"} if files else set()),"projecao SFTP divergente")
    for name in expected_dirs:
        folder=path/name;directory(folder,private=True)
        require({part.name for part in folder.iterdir()}=={Path(rel).name for rel in files if rel.startswith(name+"/")},"arquivos SFTP divergentes")
    for name,(body,mode) in files.items():
        require(read_bytes(path/name,mode,len(body))==body,"configuracao SFTP alterada")
    return True
