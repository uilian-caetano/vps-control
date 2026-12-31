"""Exact mixed-auth filesystem transition; no daemon or PAM activation here.

The caller holds root maintenance and account locks, proves the dedicated
daemon stopped/idle and authenticates the request. Hashes exist only in
memory and the one root-private password file; the durable journal contains
only digests. No old/new credential file is staged into transaction history.
Interrupted changes require independent review, never blind replay.
"""
import os
from pathlib import Path
from site_sftp_mixed_inventory import projection
from site_sftp_auth_policy import PAM_SERVICE,pam_config
from site_sftp_files import secure_dir,check,replace,manifest
from site_hosting_transaction import require,directory,create,journal,sync_directory
from site_sftp_store import read_bytes


def actual(config,units,pam,files):
    result={}
    for rel,pair in files.items():
        part=Path(rel)
        require(not part.is_absolute() and ".." not in part.parts,"projecao invalida")
        if part.parts[0]=="units":
            require(len(part.parts)==2,"unidade invalida");path=units/part.name
        elif rel in {"sshd_config","passwords"}:path=config/rel
        elif part.parts[0]=="keys":
            require(len(part.parts)==2,"chave invalida");path=config/rel
        else:
            require(rel=="pam/"+PAM_SERVICE,"PAM externo")
            # Dedicated PAM policy is a separately installed, immutable root
            # prerequisite. The worker never writes /etc/pam.d.
            continue
        require(path not in result,"destino duplicado");result[path]=pair
    return result


def verify_actual(config,units,pam,records,hashes,*,alias=False):
    config,units,pam=map(Path,(config,units,pam))
    files=projection(records,hashes,alias=alias);paths=actual(config,units,pam,files)
    secure_dir(units);secure_dir(pam)
    for folder in (units,pam,config):
        if os.path.lexists(folder):
            directory(folder);require(not any(p.name.startswith(".sftp-") for p in folder.iterdir()),"escrita SFTP interrompida")
    prefix=r"srv-vps\x2dcontrol-sftp-vps\x2dsite\x2d"
    expected={Path(name).name for name in files if name.startswith("units/") and name.endswith(".mount")}
    managed={p.name for p in units.iterdir() if p.name.startswith(prefix) and p.name.endswith(".mount")}
    require(managed==expected,"mount SFTP nao gerenciado")
    if os.path.lexists(config):
        secure_dir(config);keys=config/"keys"
        if os.path.lexists(keys):
            secure_dir(keys);require({p.name for p in keys.iterdir()}=={Path(n).name for n in files if n.startswith("keys/")},
                                     "chaves SFTP nao gerenciadas")
        else:require(not any(n.startswith("keys/") for n in files),"diretorio de chaves ausente")
    else:require(not files,"configuracao SFTP ausente")
    for path,pair in paths.items():check(path,pair)
    policy=pam/PAM_SERVICE
    if "pam/"+PAM_SERVICE in files or os.path.lexists(policy):
        check(policy,(pam_config().encode("ascii"),0o644))
    for path in (config/"passwords",config/"sshd_config",units/"vps-control-sftp.service"):
        if path not in paths:check(path,None)
    return True


def apply(old,new,old_hashes,new_hashes,transaction,*,config,units,pam,stopped,verify_candidate,old_alias=False,new_alias=False):
    """Stopped daemon + verified candidate before write; exact reverse rollback.

    Candidate validation receives only the sshd config and records (digests,
    public keys), never the bcrypt values. A power loss may leave the
    transaction marked preparing/review; caller must not retry it.
    """
    config,units,pam,transaction=map(Path,(config,units,pam,transaction))
    directory(transaction.parent,private=True)
    require(stopped() is True,"daemon SFTP deve estar parado")
    old_files=projection(old,old_hashes,alias=old_alias);new_files=projection(new,new_hashes,alias=new_alias)
    verify_actual(config,units,pam,old,old_hashes,alias=old_alias)
    before=actual(config,units,pam,old_files);after=actual(config,units,pam,new_files)
    for path in after.keys()-before.keys():check(path,None)
    if "pam/"+PAM_SERVICE in new_files:check(pam/PAM_SERVICE,(pam_config().encode("ascii"),0o644))
    transaction.mkdir(mode=0o700);directory(transaction,private=True)
    # Only the non-secret sshd configuration is staged for sshd -t/-T.
    candidate=transaction/"sshd_config"
    if new_files:create(candidate,new_files["sshd_config"][0],0o600)
    require(verify_candidate(candidate if new_files else None,new) is True,"configuracao candidata recusada")
    if new_files:require(read_bytes(candidate,0o600)==new_files["sshd_config"][0],"candidato alterado")
    require(stopped() is True,"daemon SFTP voltou a executar")
    record={"status":"preparing","old":manifest(old_files),"new":manifest(new_files)}
    marker=transaction/"transaction.json";journal(marker,record,initial=True)
    changed=[]
    try:
        if new_files:
            directory(config.parent);secure_dir(config,make=True);secure_dir(config/"keys",make=True)
        for path in sorted(before.keys()|after.keys(),key=str):
            previous,following=before.get(path),after.get(path)
            if previous==following:continue
            changed.append((path,previous,following))
            replace(path,previous,following)
        verify_actual(config,units,pam,new,new_hashes,alias=new_alias)
        journal(marker,{**record,"status":"staged"})
        return True
    except BaseException as error:
        try:
            # No rollback over drift and no re-opening a daemon.
            require(stopped() is True,"daemon nao parado durante rollback")
            for path,previous,following in reversed(changed):
                try:check(path,previous);continue
                except (OSError,RuntimeError):pass
                replace(path,following,previous)
            verify_actual(config,units,pam,old,old_hashes,alias=old_alias)
            journal(marker,{**record,"status":"rolled_back"})
        except BaseException as rollback:
            journal(marker,{**record,"status":"review"})
            raise RuntimeError("rollback SFTP misto exige revisao") from rollback
        raise RuntimeError("projecao SFTP mista restaurada") from error
