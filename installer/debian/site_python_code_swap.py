"""Exact private code swap and recovery, run only under the site's UID.

The root coordinator must stop the site's socket/service under exclusive
maintenance locks before invoking either mutation. No live runtime, venv,
database or public tree is accessed by these helpers.
"""
import hashlib,json,os,re,stat
from pathlib import Path
from site_python_stage import DIR_FLAGS,owned_dir,subdir,JOB
from site_python_bundle import MAX_FILE,MAX_TOTAL,MAX_ENTRIES,path_parts
from site_files import rename_new

SHA=re.compile(r'[a-f0-9]{64}\Z')
NAMES=('main.py','uploaded_app')


def read_file(parent,name,uid,gid,limit):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=parent)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_uid!=uid or before.st_gid!=gid or before.st_nlink!=1 or stat.S_IMODE(before.st_mode)!=0o600 or not 0<=before.st_size<=limit:
            raise ValueError('arquivo Python divergente')
        with os.fdopen(fd,'rb',closefd=False) as stream:body=stream.read(limit+1)
        after=os.fstat(fd);current=os.stat(name,dir_fd=parent,follow_symlinks=False)
        keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
        if len(body)!=before.st_size or any(getattr(before,k)!=getattr(after,k) or getattr(before,k)!=getattr(current,k) for k in keys):
            raise ValueError('arquivo Python alterado')
        return body
    finally:os.close(fd)


def package_sha(parent,name,uid,gid):
    fd=os.open(name,DIR_FLAGS,dir_fd=parent)
    count=0;file_count=0;total=0;records=[]
    try:
        def walk(current,prefix):
            nonlocal count,file_count,total
            owned_dir(current,uid,gid)
            for leaf in sorted(os.listdir(current)):
                path=prefix+leaf;path_parts(path)
                count+=1
                if count>(MAX_ENTRIES+1)*8:raise ValueError('limite de caminhos Python')
                info=os.stat(leaf,dir_fd=current,follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    child=os.open(leaf,DIR_FLAGS,dir_fd=current)
                    try:records.append((path+'/',None));walk(child,path+'/')
                    finally:os.close(child)
                else:
                    file_count+=1
                    if file_count>MAX_ENTRIES+1:raise ValueError('limite de arquivos Python')
                    body=read_file(current,leaf,uid,gid,MAX_FILE)
                    total+=len(body)
                    if total>MAX_TOTAL:raise ValueError('limite de codigo Python')
                    records.append((path,hashlib.sha256(body).hexdigest()))
        walk(fd,'')
    finally:os.close(fd)
    return hashlib.sha256(json.dumps(sorted(records),separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()


def parts(fd,uid,gid):
    if fd is None:return {name:None for name in NAMES}
    owned_dir(fd,uid,gid);result={}
    for name in NAMES:
        try:os.stat(name,dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:result[name]=None;continue
        result[name]=(hashlib.sha256(read_file(fd,name,uid,gid,MAX_FILE)).hexdigest()
                      if name=='main.py' else package_sha(fd,name,uid,gid))
    return result


def validate_parts(value,*,candidate=False):
    if not isinstance(value,dict) or set(value)!=set(NAMES):raise ValueError('manifesto Python invalido')
    for name in NAMES:
        x=value[name]
        if x is None and name=='uploaded_app' and not candidate:continue
        if not isinstance(x,str) or not SHA.fullmatch(x):raise ValueError('manifesto Python invalido')
    return dict(value)


def digest(value):
    return hashlib.sha256(json.dumps(validate_parts(value),sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()


def app_fd(app,job,uid,gid):
    if (type(uid) is not int or uid<=0 or type(gid) is not int or gid<=0
            or os.geteuid()!=uid or os.getegid()!=gid or not isinstance(job,str) or not JOB.fullmatch(job)):
        raise ValueError('troca exige UID dedicado')
    app=Path(app)
    if app.name!='app':raise ValueError('diretorio Python invalido')
    fd=os.open(app,DIR_FLAGS)
    try:owned_dir(fd,uid,gid)
    except BaseException:os.close(fd);raise
    return fd


def child(parent,name,uid,gid,*,optional=False):
    try:fd=os.open(name,DIR_FLAGS,dir_fd=parent)
    except FileNotFoundError:
        if optional:return None
        raise
    try:
        owned_dir(fd,uid,gid)
        if not set(os.listdir(fd))<=set(NAMES):raise ValueError('diretorio de transacao inesperado')
        return fd
    except BaseException:os.close(fd);raise


def move(name,source,dest):
    # Atomic Linux renameat2(RENAME_NOREPLACE), even if a destination
    # appears after preflight. Same-site data is never overwritten.
    rename_new(source,name,dest,name)
    os.fsync(source);os.fsync(dest)


def live_snapshot(app,job,uid,gid):
    fd=app_fd(app,job,uid,gid)
    try:return validate_parts(parts(fd,uid,gid))
    finally:os.close(fd)


def snapshot(app,job,uid,gid):
    fd=app_fd(app,job,uid,gid);stage=None
    try:
        stage=child(fd,'.deploy-'+job,uid,gid)
        return {'previous':validate_parts(parts(fd,uid,gid)),
                'candidate':validate_parts(parts(stage,uid,gid),candidate=True)}
    finally:
        if stage is not None:os.close(stage)
        os.close(fd)


def switch(app,job,previous,candidate,uid,gid):
    previous=validate_parts(previous);candidate=validate_parts(candidate,candidate=True)
    if previous==candidate:raise ValueError('codigo identico')
    fd=app_fd(app,job,uid,gid);stage=backup=None
    try:
        stage=child(fd,'.deploy-'+job,uid,gid)
        if parts(fd,uid,gid)!=previous or parts(stage,uid,gid)!=candidate:
            raise ValueError('codigo Python mudou')
        backup=subdir(fd,'.previous-'+job,uid,gid,new=True)
        for name in NAMES:
            if previous[name] is not None:move(name,fd,backup)
            move(name,stage,fd)
        if parts(fd,uid,gid)!=candidate or parts(backup,uid,gid)!=previous or any(parts(stage,uid,gid).values()):
            raise ValueError('troca Python divergente')
        return True
    finally:
        for x in (backup,stage,fd):
            if x is not None:os.close(x)


def restore(app,job,previous,candidate,uid,gid):
    previous=validate_parts(previous);candidate=validate_parts(candidate,candidate=True)
    fd=app_fd(app,job,uid,gid);stage=backup=None
    try:
        stage=child(fd,'.deploy-'+job,uid,gid)
        backup=child(fd,'.previous-'+job,uid,gid,optional=True)
        live,staged,saved=parts(fd,uid,gid),parts(stage,uid,gid),parts(backup,uid,gid)
        plan={}
        # Validate the entire physical arrangement before moving anything.
        for name in NAMES:
            old,new=previous[name],candidate[name]
            arrangement=(live[name],staged[name],saved[name])
            if arrangement==(old,new,None):plan[name]=0
            elif old is not None and arrangement==(None,new,old):plan[name]=1
            elif arrangement==(new,None,old):plan[name]=2
            else:raise ValueError('estado parcial Python desconhecido')
            if plan[name] and old is not None and backup is None:raise ValueError('backup Python ausente')
        for name,step in plan.items():
            if step==2:move(name,fd,stage)
            if step and previous[name] is not None:move(name,backup,fd)
        if parts(fd,uid,gid)!=previous or parts(stage,uid,gid)!=candidate or any(parts(backup,uid,gid).values()):
            raise ValueError('restauracao Python divergente')
        return True
    finally:
        for x in (backup,stage,fd):
            if x is not None:os.close(x)
