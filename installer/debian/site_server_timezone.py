"""Read-only host timezone evidence and exact plan for America/Sao_Paulo.

No clock adjustment, timer mutation, or system calls in the pure plan.
A later administrative executor must hold maintenance locks, obtain a real
snapshot/TOTP confirmation, persist a private journal and check timers.
"""
import hashlib,os,re,stat
from pathlib import Path

ZONE='America/Sao_Paulo'
ZONEINFO=Path('/usr/share/zoneinfo')
LOCALTIME=Path('/etc/localtime')
TIMEZONE=Path('/etc/timezone')
SAFE=re.compile(r'[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*\Z')
MAX_TZ=131072

def require(value,message):
    if not value:raise ValueError(message)

def zone_name(value):
    require(isinstance(value,str) and 1<=len(value)<=128 and SAFE.fullmatch(value)
            and all(x not in ('.','..') for x in value.split('/')),'zona de horario invalida')
    return value

def root_file(path,limit,owner=0):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as source:
        first=os.fstat(source.fileno())
        require(stat.S_ISREG(first.st_mode) and first.st_uid==owner and not first.st_mode&0o022
                and 0<first.st_size<=limit,'arquivo de fuso inseguro')
        value=source.read(limit+1);last=os.fstat(source.fileno())
        require(len(value)==first.st_size and (first.st_dev,first.st_ino,first.st_size,first.st_mtime_ns)==
                (last.st_dev,last.st_ino,last.st_size,last.st_mtime_ns),'arquivo de fuso alterado')
        return value

def zone_data(root,name,owner=0):
    name=zone_name(name);root=Path(root)
    target=(root/name).resolve(strict=True)
    require(target.is_relative_to(root) and target!=root,'zona fora do banco de fusos')
    # All ancestor directories under zoneinfo must be root-owned and unwritable
    # by non-root; allow package-owned timezone aliases resolving inside it.
    for path in [root,*target.parents]:
        if path!=root and not path.is_relative_to(root):continue
        info=path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid==owner and not info.st_mode&0o022,'banco de fusos inseguro')
    data=root_file(target,MAX_TZ,owner)
    require(data.startswith(b'TZif'),'formato de fuso invalido')
    return data

def inspect(*,zone_root=ZONEINFO,localtime=LOCALTIME,timezone=TIMEZONE,owner=0):
    root=Path(zone_root).resolve(strict=True);localtime=Path(localtime);timezone=None if timezone is None else Path(timezone)
    desired=zone_data(root,ZONE,owner)
    info=localtime.lstat()
    require(info.st_uid==owner,'fuso local inseguro')
    text=None
    if timezone is not None and os.path.lexists(timezone):
        text=zone_name(root_file(timezone,129,owner).decode('ascii').strip())
    if stat.S_ISLNK(info.st_mode):
        target=localtime.resolve(strict=True)
        require(target.is_relative_to(root),'link local fora do banco de fusos')
        # Retain the named alias in /etc/localtime if present, not the
        # canonical alias resolution (Etc/UTC and UTC can have same bytes).
        name=zone_name(str(target.relative_to(root)))
        raw=zone_data(root,name,owner)
        original=os.readlink(localtime)
        candidate=Path(original) if os.path.isabs(original) else localtime.parent/original
        candidate=Path(os.path.abspath(candidate))
        if candidate.is_relative_to(root):
            named=zone_name(str(candidate.relative_to(root)))
            if zone_data(root,named,owner)==raw:name=named
        kind='symlink'
    else:
        raw=root_file(localtime,MAX_TZ,owner)
        require(raw.startswith(b'TZif'),'fuso local invalido')
        # A copied tzfile without a matching textual timezone is ambiguous;
        # do not infer an arbitrary zone from matching bytes.
        require(text is not None and zone_data(root,text,owner)==raw,'timezone local ambiguo')
        name=text;kind='copy'
    if text is not None:
        require(zone_data(root,text,owner)==raw,'metadados de fuso divergentes')
    return {'current':name,'desired':ZONE,'kind':kind,'text':text,
            'local_sha256':hashlib.sha256(raw).hexdigest(),
            'target_sha256':hashlib.sha256(desired).hexdigest(),
            'ready':name==ZONE and raw==desired}

def approval(value):
    import json
    require(isinstance(value,dict) and set(value)=={'current','desired','kind','text','local_sha256','target_sha256','ready'}
            and value['desired']==ZONE and value['kind'] in ('copy','symlink') and type(value['ready']) is bool,
            'plano de fuso invalido')
    zone_name(value['current'])
    if value['text'] is not None:zone_name(value['text'])
    require(all(isinstance(value[k],str) and re.fullmatch(r'[0-9a-f]{64}',value[k])
                for k in ('local_sha256','target_sha256')),'prova de fuso invalida')
    require(value['ready']==(value['current']==ZONE and value['local_sha256']==value['target_sha256']),'prova de fuso incoerente')
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()
