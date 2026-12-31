"""fixed site-UID child; stdout contains only framed data."""
import argparse,os,stat,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_sftp_private_scope import capture,check_names,DATABASE,MAX_DATABASES,MAX_TOTAL
from site_sftp_private_frames import emit,header
from site_hosting_transaction import require
from site_specs import SiteSpec
from site_log_scope import FILES,initialize,prepare_file
from site_sqlite import regular

def prepare(root,uid,gid):
    require(os.geteuid()==uid and os.getegid()==gid and uid>0 and gid>0,"identidade do filho inválida")
    root=Path(root);base=root.lstat()
    require(root.resolve()==root and stat.S_ISDIR(base.st_mode) and base.st_uid==uid
            and stat.S_IMODE(base.st_mode)==0o750,"raiz de site divergente")
    # These directories are outside the document root and remain writable by
    # the application UID; never change mode/owner of a pre-existing path.
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        try:os.mkdir('data',0o700,dir_fd=fd)
        except FileExistsError:pass
        i=os.stat('data',dir_fd=fd,follow_symlinks=False)
        require(stat.S_ISDIR(i.st_mode) and i.st_uid==uid and i.st_gid==gid
                and stat.S_IMODE(i.st_mode)==0o700 and i.st_dev==base.st_dev,"data privada divergente")
        os.fsync(fd)
    finally:os.close(fd)
    initialize(root,uid,gid)
    prepare_file(root,uid,gid,'application.log')
    return True

def catalog(root):
    # Bound scanning even when site has very many unrelated files. Refuse
    # unexpected matching objects rather than silently copying unsafe entries.
    data=Path(root)/'data';logs=Path(root)/'log';dbs=[]
    with os.scandir(data) as entries:
        for count,row in enumerate(entries,1):
            require(count<=1000,"data contém arquivos demais")
            if not DATABASE.fullmatch(row.name):continue
            regular(data/row.name)
            require(row.stat(follow_symlinks=False).st_gid==os.getegid(),"grupo SQLite divergente")
            dbs.append(row.name);require(len(dbs)<=MAX_DATABASES,"bancos demais")
    available=[name for name in FILES if os.path.lexists(logs/name)]
    return check_names(dbs,available)

def produce(root,stream,uid,gid,cap):
    require(type(cap) is int and 0<cap<=MAX_TOTAL,"limite inválido")
    prepare(root,uid,gid)
    dbs,logs=catalog(root)
    with tempfile.TemporaryDirectory(prefix='vps-sftp-private-') as staging:
        capture(root,Path(staging),uid,gid,dbs,logs,guard=lambda:True,max_bytes=cap)
        require(catalog(root)==(dbs,logs),"catálogo mudou durante snapshot")
        stream.write(header({'databases':dbs,'logs':logs}))
        emit(staging,stream,dbs,logs,max_bytes=cap)
    return True

def main():
    p=argparse.ArgumentParser()
    p.add_argument('slug');p.add_argument('uid',type=int);p.add_argument('gid',type=int);p.add_argument('cap',type=int)
    a=p.parse_args();os.umask(0o077)
    site=SiteSpec(a.slug,'probe.test',local=True)
    require(os.getgroups()==[],"grupos suplementares proibidos")
    fields=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    require(fields['NoNewPrivs'].strip()=='1' and all(int(fields[k],16)==0 for k in ('CapEff','CapPrm','CapInh','CapAmb')),
            "filho de exporte mantém privilégios")
    produce(Path(site.root).parent,sys.stdout.buffer,a.uid,a.gid,a.cap)

if __name__=='__main__':main()
