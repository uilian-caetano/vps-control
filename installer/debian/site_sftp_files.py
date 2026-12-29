"""Reversible projection into the dedicated SFTP configuration paths.

Only a lifecycle adapter holding maintenance/account locks may call this
module, after verifying the isolated sshd is stopped and users are idle. It
never starts services, edits admin SSH, creates host keys or mounts trees.
Test fixtures use private synthetic root paths, never /etc of the host.
"""
import os,stat,tempfile
from pathlib import Path
from site_hosting_transaction import require,directory,create,journal,sync_directory,digest
from site_sftp_store import projection,stage_projection,verify_projection,read_bytes


def owner_group():return 0 if os.geteuid()==0 else os.getegid()


def secure_dir(path,*,make=False):
    path=Path(path)
    if make and not os.path.lexists(path):
        path.mkdir(mode=0o755);os.chown(path,os.geteuid(),owner_group());path.chmod(0o755);sync_directory(path.parent)
    info=path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid() and info.st_gid==owner_group() and stat.S_IMODE(info.st_mode)==0o755,'diretorio SFTP inseguro')


def actual(config,units,files):
    paths={}
    for rel,pair in files.items():
        part=Path(rel);require(not part.is_absolute() and '..' not in part.parts,'projecao invalida')
        if part.parts[0]=='units':require(len(part.parts)==2,'unidade invalida');path=units/part.name
        elif rel=='sshd_config':path=config/rel
        else:require(len(part.parts)==2 and part.parts[0]=='keys','chave invalida');path=config/rel
        paths[path]=pair
    return paths


def check(path,pair):
    if pair is None:require(not os.path.lexists(path),'recurso SFTP nao gerenciado');return
    body,mode=pair;info=path.lstat()
    require(info.st_gid==owner_group() and read_bytes(path,mode,len(body))==body,'arquivo SFTP alterado')


def write_new(path,pair):
    body,mode=pair;create(path,body,mode);os.chown(path,os.geteuid(),owner_group());sync_directory(path.parent);check(path,pair)


def replace(path,old,new):
    check(path,old)
    if old==new:return
    if old is None:write_new(path,new);return
    if new is None:path.unlink();sync_directory(path.parent);check(path,None);return
    body,mode=new;fd,name=tempfile.mkstemp(prefix='.sftp-',dir=path.parent);tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:
            os.fchown(stream.fileno(),os.geteuid(),owner_group());os.fchmod(stream.fileno(),mode)
            stream.write(body);stream.flush();os.fsync(stream.fileno())
        check(path,old);os.replace(tmp,path);sync_directory(path.parent);check(path,new)
    finally:tmp.unlink(missing_ok=True)


def manifest(files):return {name:{'sha256':digest(body),'mode':mode} for name,(body,mode) in files.items()}


def verify_actual(config,units,records):
    config,units=Path(config),Path(units);files=projection(records);paths=actual(config,units,files)
    secure_dir(units)
    mount_prefix=r"srv-vps\x2dcontrol-sftp-vps\x2dsite\x2d"
    expected={Path(name).name for name in files if name.startswith("units/") and name.endswith(".mount")}
    managed={path.name for path in units.iterdir() if path.name.startswith(mount_prefix) and path.name.endswith(".mount")}
    require(managed==expected,"unidade mount SFTP nao gerenciada")
    if os.path.lexists(config):
        secure_dir(config)
        keys=config/'keys'
        if os.path.lexists(keys):
            secure_dir(keys);require({p.name for p in keys.iterdir()}=={Path(n).name for n in files if n.startswith('keys/')},'chaves SFTP nao gerenciadas')
        else:require(not any(n.startswith('keys/') for n in files),'diretorio de chaves ausente')
    else:require(not files,'configuracao SFTP ausente')
    for path,pair in paths.items():check(path,pair)
    if not files:check(config/'sshd_config',None);check(units/'vps-control-sftp.service',None)
    return True


def apply_files(old,new,transaction,*,config,units,stopped,verify_candidate):
    """Write only exact managed files; durable journal and reverse rollback.

    Hooks must independently prove daemon stopped and validate candidate
    configuration. This is a filesystem step, not approval to start sshd.
    """
    config,units,transaction=map(Path,(config,units,transaction));directory(transaction.parent,private=True)
    require(stopped() is True,'daemon SFTP deve estar parado')
    old_files,new_files=projection(old),projection(new)
    verify_actual(config,units,old)
    before=actual(config,units,old_files);after=actual(config,units,new_files)
    for path in after.keys()-before.keys():check(path,None)
    transaction.mkdir(mode=0o700);transaction.chmod(0o700);directory(transaction,private=True)
    stage_projection(transaction/'before',old);stage_projection(transaction/'after',new)
    require(verify_candidate(transaction/'after',new) is True,'configuracao candidata recusada')
    verify_projection(transaction/'after',new)
    require(stopped() is True,'daemon SFTP voltou a executar')
    record={'status':'preparing','old':manifest(old_files),'new':manifest(new_files)};marker=transaction/'transaction.json';journal(marker,record,initial=True)
    changed=[]
    try:
        if new_files:
            directory(config.parent);secure_dir(config,make=True);secure_dir(config/'keys',make=True)
        for path in sorted(before.keys()|after.keys(),key=str):
            previous,following=before.get(path),after.get(path)
            if previous==following:continue
            # Record intent in memory before the write; ambiguous partial writes
            # are deliberately left marked review rather than overwritten.
            changed.append((path,previous,following));replace(path,previous,following)
        verify_actual(config,units,new);journal(marker,{**record,'status':'staged'});return True
    except BaseException as error:
        try:
            for path,previous,following in reversed(changed):
                try:check(path,previous);continue
                except (OSError,RuntimeError):pass
                replace(path,following,previous)
            verify_actual(config,units,old);journal(marker,{**record,'status':'rolled_back'})
        except BaseException as rollback:
            journal(marker,{**record,'status':'review'});raise RuntimeError('rollback SFTP requer revisao') from rollback
        raise RuntimeError('projecao SFTP restaurada') from error
