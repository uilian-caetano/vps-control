"""Syntax and per-user effective validation for key/password-only policies."""
import os,tempfile
from pathlib import Path
from site_sftp_mixed_inventory import validate,site_for
from site_sftp_auth_policy import config,effective
from site_sftp_sshd import run,SSHD,KEYGEN,HOST,verify_hostkey
from site_sftp_store import read_bytes
from site_hosting_transaction import require,create


def entries(records):
    records=validate(records)
    return [(site_for(r),r["method"]) for r in records]


def proof(path,records,*,host=HOST):
    selected=entries(records);require(bool(selected),"inventario SFTP vazio")
    host=Path(host)
    for site,_ in selected:
        output=run(SSHD,"-T","-f",str(path),"-C","user="+site.user+",host=localhost,addr=127.0.0.1").stdout
        effective(output,selected,site.user,hostkey=str(host))
    return True


def verify_candidate(path,records):
    selected=entries(records)
    if not selected:return path is None
    path=Path(path);expected=config(selected).encode("ascii")
    require(read_bytes(path,0o600,len(expected))==expected,"candidato sshd divergente")
    if os.path.lexists(HOST):
        verify_hostkey(HOST)
        return proof(path,records)
    # First grant: a disposable key proves syntax and per-user policy
    # without generating/activating the actual server host key.
    require(not os.path.lexists(HOST.with_suffix(".pub")),"hostkey parcial")
    with tempfile.TemporaryDirectory(prefix=".syntax-",dir=path.parent) as folder:
        host=Path(folder)/"hostkey";run(KEYGEN,"-q","-t","ed25519","-N","","-f",str(host))
        source=("HostKey "+str(HOST)+"\n").encode("ascii")
        require(expected.count(source)==1,"hostkey candidata divergente")
        candidate=Path(folder)/"sshd_config"
        create(candidate,expected.replace(source,("HostKey "+str(host)+"\n").encode("ascii")),0o600)
        return proof(candidate,records,host=host)


def verify_live(records):
    require(os.geteuid()==0,"root obrigatorio");selected=entries(records)
    require(bool(selected),"inventario vazio")
    if any(mode=="password" for _,mode in selected):
        from site_sftp_password_pam import verify_policy
        verify_policy()
    verify_hostkey(HOST)
    path=HOST.parent/"sshd_config";expected=config(selected).encode("ascii")
    require(read_bytes(path,0o600,len(expected))==expected,"sshd misto divergente")
    run(SSHD,"-t","-f",str(path))
    return proof(path,records)
