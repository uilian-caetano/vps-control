"""Retire only one exact private backup staging tree, under its site UID."""
import json,os,pwd,stat,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_backup_stream_worker import ROOT,validate
from site_backup_manifest import MAX_FILES
from site_hosting_transaction import require
DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
def clean_tree(fd,uid,device):
    visited=0
    def walk(parent,depth):
        nonlocal visited
        require(depth<=17,'profundidade de staging divergente')
        for name in os.listdir(parent):
            visited+=1;require(visited<=2*MAX_FILES,'staging extenso')
            old=os.stat(name,dir_fd=parent,follow_symlinks=False)
            require(old.st_dev==device and old.st_uid==uid and not old.st_mode&0o7022,'entrada de staging insegura')
            if stat.S_ISDIR(old.st_mode):
                child=os.open(name,DIR,dir_fd=parent)
                try:
                    current=os.fstat(child);require((old.st_dev,old.st_ino)==(current.st_dev,current.st_ino),'staging mudou')
                    walk(child,depth+1)
                finally:os.close(child)
                current=os.stat(name,dir_fd=parent,follow_symlinks=False)
                require((old.st_dev,old.st_ino)==(current.st_dev,current.st_ino),'staging mudou')
                os.rmdir(name,dir_fd=parent)
            else:
                require(stat.S_ISREG(old.st_mode) and old.st_nlink==1,'entrada de staging exige revisão')
                current=os.stat(name,dir_fd=parent,follow_symlinks=False)
                require((old.st_dev,old.st_ino)==(current.st_dev,current.st_ino),'staging mudou')
                os.unlink(name,dir_fd=parent)
        os.fsync(parent)
    walk(fd,0)
    require(not os.listdir(fd),'staging não vazio')
def main():
    try:
        require(len(sys.argv)==5 and len(sys.argv[1])<=1024,'pedido inválido')
        identity=json.loads(sys.argv[1]);job=sys.argv[2];target=validate(identity,job,1)
        device,inode=map(int,sys.argv[3:])
        user=pwd.getpwnam(target.user)
        require(os.geteuid()==identity['uid']==user.pw_uid and os.getegid()==user.pw_gid
                and set(os.getgroups())<={user.pw_gid},'UID de limpeza divergente')
        path=ROOT/job/'snapshot';parent=path.parent.lstat()
        require(path.parent.resolve()==path.parent and stat.S_ISDIR(parent.st_mode) and parent.st_uid==0
                and stat.S_IMODE(parent.st_mode)==0o711,'diretório de staging divergente')
        fd=os.open(path,DIR)
        try:
            i=os.fstat(fd)
            require((i.st_dev,i.st_ino)==(device,inode) and i.st_uid==user.pw_uid
                    and stat.S_IMODE(i.st_mode)==0o700,'staging não comprovado')
            clean_tree(fd,user.pw_uid,device)
        finally:os.close(fd)
        return 0
    except BaseException:
        sys.stderr.write('Limpeza de staging recusada.\n');return 1
if __name__=='__main__':sys.exit(main())
