"""Strict, bounded site archive manifest and streaming byte verification.

No filesystem extraction, backup of live database files, root data reads, or
restore endpoint. Caller must supply a consistent exclusive snapshot; source
files, SQLite backup copies, and application code are separate scopes. Future
restore will require matching current site identity and explicit confirmation.
"""
import hashlib,json,re,stat,struct,zipfile
from pathlib import PurePosixPath
from site_specs import SiteSpec
from site_hosting_transaction import require

MAX_FILES=4096
MAX_TOTAL=256*1024*1024
MAX_FILE=64*1024*1024
MAX_MANIFEST=1024*1024
MAX_CENTRAL=4*1024*1024
MAX_ARCHIVE=MAX_TOTAL+8*1024*1024
SCOPES={'public','app','data'}
HASH=re.compile(r'[a-f0-9]{64}\Z')
NAME='manifest.json'
SQLITE_HEADER=b'SQLite format 3\x00'
SQLITE_SUFFIXES=('.sqlite3','.sqlite','.db')
# Restore readers support all three suffixes before new capture is enabled.
# Historical ordinary .db/.sqlite files remain ordinary unless their actual
# header identifies SQLite.
def sqlite_scope(path):
    return path.startswith('data/') and path.endswith(SQLITE_SUFFIXES)

def file_kind(path,header):
    safe_path(path)
    if header.startswith(SQLITE_HEADER):
        require(sqlite_scope(path),'SQLite fora da fronteira privada ou extensão suportada')
        return 'sqlite-copy'
    require(not path.endswith('.sqlite3'),'SQLite exige cópia consistente')
    return 'file'

def safe_path(raw):
    require(isinstance(raw,str) and 1<=len(raw.encode('utf-8'))<=512 and '\\' not in raw
            and not any(ord(x)<32 or ord(x)==127 for x in raw),'caminho de backup inválido')
    path=PurePosixPath(raw);parts=raw.split('/')
    require(not path.is_absolute() and len(parts)>=2 and len(parts)<=16 and parts[0] in SCOPES
            and all(p not in ('','.','..') and len(p.encode('utf-8'))<=255 for p in parts),
            'caminho de backup fora do site')
    # Never accept a live SQLite WAL, journal, lock or socket. A separate
    # producer must create consistent SQLite API copies under this scope.
    require(not parts[-1].endswith(('.sqlite3-wal','.sqlite3-shm','.sqlite3-journal','-wal','-shm','-journal')),
            'arquivo auxiliar SQLite não pode fazer parte do backup')
    return raw

def site_identity(site,site_id,created_at,uid,*,runtime):
    require(type(site) is SiteSpec and type(site_id) is int and site_id>0 and type(created_at) is int and created_at>0
            and type(uid) is int and uid>0 and runtime in ('php','python-wsgi','python-asgi'),'site de backup inválido')
    return {'slug':site.slug,'domain':site.domain,'site_id':site_id,'created_at':created_at,'uid':uid,'runtime':runtime}

def unique(pairs):
    value=dict(pairs);require(len(value)==len(pairs),'manifesto duplicado');return value

def manifest(identity,files,*,directories=None):
    require(type(identity) is dict and set(identity)=={'slug','domain','site_id','created_at','uid','runtime'},'identidade de backup inválida')
    target=SiteSpec(identity['slug'],identity['domain'],local=identity['domain'].endswith('.test'))
    require(site_identity(target,identity['site_id'],identity['created_at'],identity['uid'],runtime=identity['runtime'])==identity,
            'identidade de backup divergente')
    version=1 if directories is None else 2
    require(type(files) is list and (0 if version==2 else 1)<=len(files)<=MAX_FILES,'quantidade de arquivos de backup inválida')
    names=set();total=0
    for row in files:
        require(type(row) is dict and set(row)=={'path','size','sha256','kind'},'registro do backup inválido')
        path=safe_path(row['path']);require(path not in names,'arquivo de backup duplicado')
        require(type(row['size']) is int and 0<=row['size']<=MAX_FILE
                and type(row['sha256']) is str and HASH.fullmatch(row['sha256']),'arquivo de backup inválido')
        require(row['kind'] in ('file','sqlite-copy'),'tipo de backup inválido')
        if row['kind']=='sqlite-copy':
            require(sqlite_scope(path),'cópia SQLite fora do escopo')
        elif path.endswith('.sqlite3'):
            require(False,'SQLite exige cópia consistente')
        if identity['runtime']=='php':require(not path.startswith('app/'),'app Python fora do perfil')
        names.add(path);total+=row['size'];require(total<=MAX_TOTAL,'backup excede limite total')
    for name in names:
        require(not any(str(parent) in names for parent in PurePosixPath(name).parents),'arquivo conflita com diretório')
    require([r['path'] for r in files]==sorted(names),'manifesto fora de ordem canônica')
    result={'version':version,'site':identity,'files':files,'total_bytes':total}
    if version==2:
        require(type(directories) is list and 1<=len(directories)<=MAX_FILES,'diretórios do backup inválidos')
        paths=set()
        for path in directories:
            require(type(path) is str and (path in SCOPES or safe_path(path)==path)
                    and path not in paths and path not in names,'diretório duplicado ou conflitante')
            if identity['runtime']=='php':require(path!='app' and not path.startswith('app/'),'app Python fora do perfil')
            paths.add(path)
        require(directories==sorted(paths) and 'public' in paths
                and (identity['runtime']=='php' or 'app' in paths),'escopos ou ordem de diretórios divergentes')
        for name in paths|names:
            require(all(str(parent) in paths for parent in PurePosixPath(name).parents if str(parent)!='.'),
                    'diretório pai ausente no manifesto')
        result['directories']=directories
    return result

def bounded_zip(source):
    # Validate the fixed, comment-free end record before ZipFile allocates
    # the central directory. No multi-disk, ZIP64, appended data or comments.
    require(source.seekable(),'backup exige fluxo privado seekable')
    size=source.seek(0,2);require(22<=size<=MAX_ARCHIVE,'arquivo de backup fora do limite')
    source.seek(-22,2);end=source.read(22)
    require(len(end)==22,'fim do backup ausente')
    magic,disk,central_disk,local_count,count,central_size,central_offset,comment=struct.unpack('<4s4H2IH',end)
    require(magic==b'PK\x05\x06' and disk==central_disk==comment==0 and local_count==count and 1<=count<=MAX_FILES+1
            and 1<=central_size<=MAX_CENTRAL and central_offset+central_size==size-22,
            'diretório central do backup inválido')
    source.seek(0)
    return count


def verify_archive(source,expected_identity):
    """Check contents, never extract; caller supplies authorized private stream."""
    count=bounded_zip(source)
    with zipfile.ZipFile(source,'r') as z:
        infos=z.infolist();require(len(infos)==count,'arquivo de backup fora do limite')
        entries={}
        for item in infos:
            name=item.filename
            require(name==item.orig_filename and name not in entries and not item.is_dir() and not item.flag_bits&1
                    and item.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),'entrada de backup insegura')
            mode=(item.external_attr>>16)&0xffff
            require(item.create_system==3 and stat.S_ISREG(mode) and not mode&0o7000,'entrada não regular no backup')
            if name!=NAME:safe_path(name)
            cap=MAX_MANIFEST if name==NAME else MAX_FILE
            require(0<=item.file_size<=cap,'entrada de backup excedeu limite')
            entries[name]=item
        require(NAME in entries,'manifesto de backup ausente')
        with z.open(entries[NAME]) as f:raw=f.read(MAX_MANIFEST+1)
        require(len(raw)<=MAX_MANIFEST,'manifesto de backup extenso')
        value=json.loads(raw,object_pairs_hook=unique)
        require(type(value) is dict and type(value.get('version')) is int and value['version'] in (1,2)
                and set(value)==({'version','site','files','total_bytes'}|({'directories'} if value['version']==2 else set()))
                and value['site']==expected_identity and type(value['total_bytes']) is int,'backup pertence a outro site')
        verified=manifest(value['site'],value['files'],directories=value.get('directories'));require(verified==value,'manifesto divergente')
        require(set(entries)=={NAME}|{r['path'] for r in value['files']},'entradas de backup não correspondem ao manifesto')
        for row in value['files']:
            item=entries[row['path']];require(item.file_size==row['size'],'tamanho de backup divergente')
            count=0;digest=hashlib.sha256();header=b''
            with z.open(item) as stream:
                while True:
                    data=stream.read(64*1024)
                    if not data:break
                    if count==0:header=data[:16]
                    count+=len(data);require(count<=row['size'],'arquivo de backup excedeu manifesto')
                    digest.update(data)
            require(count==row['size'] and digest.hexdigest()==row['sha256'],'integridade do backup divergente')
            require(file_kind(row['path'],header)==row['kind'] and (row['kind']!='sqlite-copy' or count>=100),
                    'conteúdo SQLite sem prova de cópia')
        return {'files':len(value['files']),'total_bytes':value['total_bytes']}
