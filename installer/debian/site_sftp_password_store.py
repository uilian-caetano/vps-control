"""Read-only verification of a private SFTP bcrypt password projection.

The registry stores only digest references. This module reads hashes only
inside the root lifecycle, compares the exact canonical file and refuses
orphans or unexpected modes. It does not create or mutate credentials.
"""
import os,stat
from pathlib import Path
from site_sftp_mixed_inventory import validate,credential_digest
from site_sftp_auth_policy import password_hash,password_file
from site_sftp_mixed_inventory import site_for
from site_hosting_transaction import require,directory

MAX=16*1024


def parse(raw,records):
    records=validate(records)
    selected={r["user"]:r["credential_sha256"] for r in records if r["method"]=="password"}
    require(isinstance(raw,bytes) and len(raw)<=MAX,"arquivo de senhas invalido")
    if not selected:
        require(raw==b"","credencial SFTP orfa")
        return {}
    require(raw.endswith(b"\n"),"arquivo de senhas nao canonico")
    try:lines=raw.decode("ascii").splitlines()
    except UnicodeError:raise ValueError("arquivo de senhas invalido") from None
    hashes={}
    for line in lines:
        parts=line.split(":")
        require(len(parts)==2 and parts[0] in selected and parts[0] not in hashes,"credencial SFTP divergente")
        user,value=parts;password_hash(value)
        require(credential_digest(value)==selected[user],"credencial SFTP divergente")
        hashes[user]=value
    require(set(hashes)==set(selected),"credencial SFTP ausente")
    choices=[(site_for(r),r["method"]) for r in records]
    require(password_file(choices,hashes).encode("ascii")==raw,"arquivo de senhas nao canonico")
    return hashes


def read(config,records):
    records=validate(records);config=Path(config);path=config/"passwords"
    selected=any(r["method"]=="password" for r in records)
    if not selected:
        require(not os.path.lexists(path),"arquivo de senhas orfao")
        return {}
    directory(config)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        owner_group=0 if os.geteuid()==0 else os.getegid()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_gid==owner_group
                and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600 and 0<info.st_size<=MAX,
                "arquivo de senhas inseguro")
        raw=os.read(fd,MAX+1);require(len(raw)==info.st_size,"arquivo de senhas alterado")
    finally:os.close(fd)
    return parse(raw,records)
