"""exact bounded stream from site-UID child to supervisor.

Supervisor reads bytes from child only. No root traversal of site-owned paths.
Caller owns and validates the fresh root-private staging directory and must not
publish it until child exit is zero, guard reverified and manifest checked.
"""
import hashlib,json,os,stat,struct
from pathlib import Path
from site_sftp_private_scope import check_names,MAX_TOTAL
from site_log_scope import MAX_TAIL
from site_hosting_transaction import require

MAX_HEADER=8192
CHUNK=65536
def names(dbs,logs):
    dbs,logs=check_names(dbs,logs)
    return ['data/'+x for x in dbs]+['logs/'+x for x in logs]

def exact(stream,amount):
    require(type(amount) is int and 0<=amount<=MAX_TOTAL,"leitura inválida")
    output=bytearray()
    while len(output)<amount:
        part=stream.read(min(CHUNK,amount-len(output)))
        require(type(part) is bytes and 0<len(part)<=amount-len(output),"stream truncado")
        output.extend(part)
    return bytes(output)

def header(value):
    data=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
    require(0<len(data)<=MAX_HEADER,"cabeçalho inválido")
    return struct.pack('>I',len(data))+data

def read_header(stream):
    size=struct.unpack('>I',exact(stream,4))[0]
    require(0<size<=MAX_HEADER,"cabeçalho excede limite")
    data=exact(stream,size)
    def unique(items):
        result={}
        for k,v in items:
            require(k not in result,"chave duplicada")
            result[k]=v
        return result
    value=json.loads(data,object_pairs_hook=unique)
    require(header(value)[4:]==data,"cabeçalho não canônico")
    return value

def emit(stage,stream,dbs,logs,*,max_bytes):
    """Site UID emits files that its own validated capture created."""
    allowed=names(dbs,logs);total=0
    require(type(max_bytes) is int and 0<max_bytes<=MAX_TOTAL,"limite inválido")
    for name in allowed:
        path=Path(stage)/name
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        try:
            info=os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_gid==os.getegid()
                    and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600 and 0<=info.st_size<=max_bytes-total
                    and (not name.startswith('logs/') or info.st_size<=MAX_TAIL),"arquivo de staging inválido")
            stream.write(header({"path":name,"size":info.st_size}))
            left=info.st_size
            while left:
                data=os.read(fd,min(CHUNK,left))
                require(bool(data),"fonte truncada")
                stream.write(data);left-=len(data)
            require(not os.read(fd,1) and os.fstat(fd).st_size==info.st_size,"fonte mudou")
            total+=info.st_size
        finally:os.close(fd)
    stream.write(header({"end":True,"total":total}));stream.flush()

def receive(stream,stage_fd,dbs,logs,*,max_bytes,guard):
    """Supervisor receives into root-private candidate; no activation here."""
    allowed=names(dbs,logs);total=0;out=[];folders={}
    require(type(max_bytes) is int and 0<max_bytes<=MAX_TOTAL and callable(guard) and guard() is True,"limite/fronteira inválida")
    base=os.fstat(stage_fd)
    require(stat.S_ISDIR(base.st_mode) and base.st_uid==os.geteuid() and stat.S_IMODE(base.st_mode)==0o700
            and not os.listdir(stage_fd),"staging do supervisor não é privado/vazio")
    try:
        for folder in ('data','logs'):
            os.mkdir(folder,0o700,dir_fd=stage_fd)
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=stage_fd)
            info=os.fstat(fd)
            require(info.st_uid==os.geteuid() and stat.S_IMODE(info.st_mode)==0o700,"subdiretório inválido")
            folders[folder]=fd
        for name in allowed:
            require(guard() is True,"fronteira perdida")
            item=read_header(stream)
            require(type(item) is dict and set(item)=={'path','size'} and item['path']==name
                    and type(item['size']) is int and 0<=item['size']<=max_bytes-total
                    and (not name.startswith('logs/') or item['size']<=MAX_TAIL),"entrada não pedida ou excedente")
            folder,filename=name.split('/')
            fd=os.open(filename,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=folders[folder])
            with os.fdopen(fd,'wb') as output:
                left=item['size'];hashed=hashlib.sha256();prefix=b''
                while left:
                    require(guard() is True,"fronteira perdida")
                    blob=exact(stream,min(CHUNK,left));left-=len(blob)
                    if len(prefix)<16:prefix=(prefix+blob)[:16]
                    hashed.update(blob);output.write(blob)
                if folder=='data':
                    require(prefix==b'SQLite format 3\x00',"snapshot SQLite incompatível")
                output.flush();os.fsync(output.fileno())
                info=os.fstat(output.fileno())
                require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1
                        and info.st_size==item['size'] and stat.S_IMODE(info.st_mode)==0o600,"candidato divergente")
            total+=item['size'];out.append({"path":name,"size":item['size'],"sha256":hashed.hexdigest()})
        end=read_header(stream)
        require(type(end) is dict and set(end)=={'end','total'} and end['end'] is True and type(end['total']) is int and end['total']==total
                and stream.read(1)==b'' and guard() is True,"fim do stream divergente")
        for fd in folders.values():os.fsync(fd)
        os.fsync(stage_fd)
        return {"entries":out,"bytes":total}
    finally:
        for fd in folders.values():os.close(fd)
