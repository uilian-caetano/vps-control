"""Fixed descriptor-only child runner for the site backup pipeline.

Root caller is responsible for release identity, maintenance locks, exact UID
proof and job-private files. This module never exposes a command endpoint.
"""
import fcntl,os,resource,stat,subprocess
from pathlib import Path
from site_hosting_transaction import require
from site_backup_manifest import MAX_ARCHIVE
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent'}
PYTHON='/usr/bin/python3'
PHP='/usr/bin/php8.4'
APP=Path('/opt/vps-control-panel')
# Fixed trampoline. Descriptor slots are duplicated before any remapping.
WRAP="""import fcntl,os,resource,sys
n=int(sys.argv[1]); cap=int(sys.argv[2])
original=list(map(int,sys.argv[3:3+n]))
copies=[fcntl.fcntl(fd,fcntl.F_DUPFD_CLOEXEC,20) for fd in original]
for index,fd in enumerate(copies): os.dup2(fd,index+3,inheritable=True)
for fd in copies: os.close(fd)
for fd in original:
    if fd not in range(3,3+n): os.close(fd)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
resource.setrlimit(resource.RLIMIT_FSIZE,(cap,cap))
resource.setrlimit(resource.RLIMIT_CPU,(90,90))
os.umask(0o077)
os.execv(sys.argv[3+n],sys.argv[3+n:])"""
def spawn(user,descs,command,*,limit,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL):
    require(type(user) is tuple and len(user)==2 and all(type(x) is int and x>0 for x in user)
            and type(descs) is tuple and len(descs)<=2 and len(set(descs))==len(descs)
            and all(type(x) is int and x>=3 for x in descs)
            and type(limit) is int and 0<limit<=MAX_ARCHIVE+1024*1024,'filho de backup inválido')
    return subprocess.Popen([PYTHON,'-I','-B','-c',WRAP,str(len(descs)),str(limit),*map(str,descs),*map(str,command)],
        user=user[0],group=user[1],extra_groups=[],pass_fds=descs,env=ENV,stdin=stdin,stdout=stdout,
        stderr=subprocess.DEVNULL,start_new_session=True)
def terminate(process):
    if process is not None:
        if process.poll() is None:process.kill()
        process.wait(timeout=5)

def trusted_entry(app,relative):
    app=Path(app);path=app/relative
    require(app.is_absolute() and path.resolve()==path and path.is_file(),'entrada de backup não comprovada')
    for p in (app,*[x for x in path.parents if x!=app and app in x.parents],path):
        i=p.lstat()
        require(i.st_uid==0 and not i.st_mode&0o022 and
                (stat.S_ISREG(i.st_mode) and i.st_nlink==1 if p==path else stat.S_ISDIR(i.st_mode)),
                'entrada de backup insegura')
    return str(path)
