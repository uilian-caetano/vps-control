"""Root-owned Cloudflare zone credentials; one token per explicitly authorized zone.

Legacy configuration remains an exact allowlist unless an administrator explicitly
promotes that zone. No token is returned by inventory or projected to the panel.
"""
import json
import os
from pathlib import Path
import stat
import tempfile
import sys
from contextlib import contextmanager

if __name__=="__main__":sys.path.insert(0,str(Path(__file__).resolve().parent))

from site_cloudflare import Cloudflare
from site_cloudflare_zone_policy import ID,ZonePolicy,select_zone
from site_hosting_transaction import create,directory,journal,require,sync_directory

BASE=Path("/etc/vps-control-panel")


def secret_metadata(path):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and stat.S_IMODE(info.st_mode)==0o600 and 1<=info.st_size<=256,"credencial Cloudflare insegura")


def entries(base=BASE):
    """Read only policy metadata and token stat. Never read unselected tokens."""
    from site_cloudflare_admin import secure_read
    require(os.name=="posix" and os.geteuid()==0,"requer root")
    base=Path(base);directory(base)
    found=[];legacy=base/"cloudflare.json";secret=base/"cloudflare.token"
    if os.path.lexists(legacy) or os.path.lexists(secret):
        secret_metadata(secret)
        config=json.loads(secure_read(legacy,16384));ZonePolicy.parse(config)
        found.append((config,secret,legacy,True))
    root=base/"cloudflare-zones"
    if os.path.lexists(root):
        directory(root,private=True)
        children=sorted(root.iterdir());require(len(children)<=50,"limite de zonas")
        for folder in children:
            require(ID.fullmatch(folder.name),"inventario de zonas divergente")
            directory(folder,private=True)
            require({p.name for p in folder.iterdir()}=={"config.json","token"},"registro de zona incompleto")
            config_path=folder/"config.json";token_path=folder/"token";secret_metadata(token_path)
            config=json.loads(secure_read(config_path,16384));policy=ZonePolicy.parse(config)
            require(policy.zone_id==folder.name and policy.mode=="zone","zona privada divergente")
            found.append((config,token_path,config_path,False))
    policies=[ZonePolicy.parse(item[0]) for item in found]
    require(len(found)<=50 and len({p.zone_id for p in policies})==len(found) and len({p.zone_name for p in policies})==len(found),"zonas duplicadas")
    return found


def select_credentials(names,base=BASE):
    from site_cloudflare_admin import secure_read
    found=entries(base);policy=select_zone([item[0] for item in found],names)
    config,secret,_,_=next(item for item in found if item[0]["zone_id"]==policy.zone_id)
    return config,secure_read(secret,256).decode("ascii").strip()


def summary(base=BASE):
    return [{"zone_id":p.zone_id,"zone_name":p.zone_name,"mode":p.mode,"legacy":legacy}
            for config,_,_,legacy in entries(base) for p in [ZonePolicy.parse(config)]]


@contextmanager
def maintenance():
    import fcntl
    from activate_hosting_site import LOCK
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:os.close(fd)


def verified_zone(config,token,client_type=Cloudflare):
    policy=ZonePolicy.parse(config)
    require(policy.mode=="zone","modo zona exige autorizacao explicita")
    client=client_type(token,policy.zone_id,policy.zone_name)
    client.verify_zone();client.records(policy.zone_name)
    return policy


def save_zone(zone_name,zone_id,token,*,base=BASE,client_type=Cloudflare):
    """Caller holds maintenance lock and has verified sole administrative confirmation."""
    base=Path(base);config={"zone_name":zone_name,"zone_id":zone_id,"mode":"zone","allowed_domains":[]}
    policy=ZonePolicy.parse(config);found=entries(base)
    require(len(found)<50 and all(item[0]["zone_id"]!=policy.zone_id and item[0]["zone_name"]!=policy.zone_name for item in found),"zona ja configurada; nao sobrescrever")
    verified_zone(config,token,client_type)
    root=base/"cloudflare-zones";root.mkdir(mode=0o700,exist_ok=True);directory(root,private=True)
    destination=root/policy.zone_id
    require(not os.path.lexists(destination),"registro ja existe")
    temporary=Path(tempfile.mkdtemp(prefix=".cloudflare-zone-",dir=base));directory(temporary,private=True)
    try:
        create(temporary/"token",(token+"\n").encode("ascii"),0o600)
        create(temporary/"config.json",(json.dumps(config,sort_keys=True)+"\n").encode("ascii"),0o600)
        sync_directory(temporary)
        require(not os.path.lexists(destination),"registro ja existe")
        os.rename(temporary,destination);sync_directory(root);sync_directory(base)
    finally:
        if temporary.exists():
            for name in ("token","config.json"):(temporary/name).unlink(missing_ok=True)
            temporary.rmdir()
    return policy


def promote_legacy(*,base=BASE,client_type=Cloudflare):
    """Explicit TOTP consent only: reuse existing token without copying it."""
    from site_cloudflare_admin import secure_read
    base=Path(base);found=entries(base);matches=[item for item in found if item[3]]
    require(len(matches)==1,"credencial legada ausente")
    config,secret,config_path,_=matches[0];policy=ZonePolicy.parse(config)
    require(policy.mode=="allowlist","zona ja esta habilitada")
    new={**config,"mode":"zone"}
    verified_zone(new,secure_read(secret,256).decode("ascii").strip(),client_type)
    history=base/"cloudflare-zone-history";history.mkdir(mode=0o700,exist_ok=True);directory(history,private=True)
    previous=history/(policy.zone_id+"-legacy-allowlist.json")
    require(not os.path.lexists(previous),"historico de zona ja existe; revisar")
    create(previous,(json.dumps(config,sort_keys=True)+"\n").encode("ascii"),0o600);sync_directory(history)
    journal(config_path,new)
    return ZonePolicy.parse(new)


def configure_envelope(value):
    from cloudflare_ingress import decrypt
    require(isinstance(value,dict) and set(value)=={"action","zone_name","zone_id","ciphertext"}
            and value["action"]=="dns-zone-configure" and isinstance(value["ciphertext"],str)
            and len(value["ciphertext"])==512,"pedido de zona invalido")
    # decrypt enforces exact encrypted envelope syntax and bounded token.
    token=decrypt(value["ciphertext"])
    return save_zone(value["zone_name"],value["zone_id"],token)


def main():
    import argparse,sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("summary","configure-envelope","promote-legacy"))
    parser.add_argument("--confirm",action="store_true");args=parser.parse_args()
    if not args.confirm or os.geteuid()!=0:parser.error("confirmacao root obrigatoria")
    try:
        with maintenance():
            if args.action=="summary":print(json.dumps(summary(),separators=(",",":")))
            elif args.action=="configure-envelope":
                payload=sys.stdin.buffer.read(8193);require(len(payload)<=8192,"pedido de zona grande")
                configure_envelope(json.loads(payload));print("OK zona configurada")
            else:promote_legacy();print("OK zona legada autorizada")
    except (OSError,ValueError,RuntimeError):sys.exit("FALHA: operacao de zona recusada")


if __name__=="__main__":main()
