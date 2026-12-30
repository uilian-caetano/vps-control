"""Fresh-package MariaDB receipt, not an activation or an adoption path.

Issue a private receipt only directly after an authorized fresh package install
whose preflight proved both the package and data directory absent. Later
activation must reprobe these exact metadata, package versions and masks.
No existing/untracked database may be adopted merely because it is stopped.
"""
import grp,hashlib,json,os,pwd,re,stat,subprocess
from pathlib import Path
from site_hosting_transaction import require,directory,journal
from site_hosting_tls_transaction import read_record

DATA=Path('/var/lib/mysql')
RECEIPT=Path('/var/lib/vps-control-component-worker/mariadb-prepared.json')
PACKAGES=('mariadb-server','php8.4-mysql')
MASKS=('mariadb.service','mariadb.socket')
SHA=re.compile(r'[a-f0-9]{64}\Z')
VERSION=re.compile(r'[A-Za-z0-9:.+~_-]{1,128}\Z')
MAX_ENTRIES=4096
MAX_DEPTH=5
MASK_DIR=Path('/etc/systemd/system')
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}

def hash_value(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()

def metadata_tree(root=DATA,*,uid,gid,private_group=False):
    root=Path(root)
    require(type(uid) is int and uid>0 and type(gid) is int and gid>0 and type(private_group) is bool,'identidade MariaDB inválida')
    directory(root.parent)
    require(root.resolve()==root,'raiz MariaDB não canônica')
    top=root.lstat();require(stat.S_ISDIR(top.st_mode) and (top.st_uid,top.st_gid)==(uid,gid)
                              and not stat.S_IMODE(top.st_mode)&0o027,'diretório de dados MariaDB inseguro')
    records=[]
    def stable(a,b):
        return (a.st_dev,a.st_ino,a.st_mode,a.st_uid,a.st_gid,a.st_size,a.st_mtime_ns,a.st_ctime_ns)==(
                b.st_dev,b.st_ino,b.st_mode,b.st_uid,b.st_gid,b.st_size,b.st_mtime_ns,b.st_ctime_ns)
    def walk(parent,name,parts,depth):
        require(depth<=MAX_DEPTH and len(records)<MAX_ENTRIES,'dados MariaDB exigem revisão')
        info=os.stat(name,dir_fd=parent,follow_symlinks=False);mode=stat.S_IMODE(info.st_mode)
        # A regular server file may be group-writable when both owner and
        # GID are the dedicated mysql identity and its group is independently
        # proved private. Never permit group-write on directories, root-owned
        # files, external groups, or any world-writable/special-mode entry.
        own_group_file=private_group and stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid)==(uid,gid)
        require(info.st_dev==top.st_dev and info.st_uid in (0,uid) and info.st_gid in (0,gid)
                and not mode&0o002 and (not mode&0o020 or own_group_file)
                and not mode&0o7000,'metadados MariaDB inseguros')
        is_dir=stat.S_ISDIR(info.st_mode)
        require(is_dir or (stat.S_ISREG(info.st_mode) and info.st_nlink==1),'entrada MariaDB inesperada')
        rel='/'.join(parts) or '.'
        require(len(rel)<=255 and all(part not in ('..','') and not any(ord(c)<32 for c in part) for part in parts),
                'caminho MariaDB inválido')
        records.append([rel,'dir' if is_dir else 'file',info.st_dev,info.st_ino,info.st_uid,info.st_gid,mode,
                        info.st_size,info.st_mtime_ns,info.st_ctime_ns])
        if is_dir:
            fd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
            try:
                require(stable(info,os.fstat(fd)),'diretório MariaDB mudou durante prova')
                children=sorted(os.listdir(fd))
                require(len(children)+len(records)<=MAX_ENTRIES,'inventário MariaDB extenso')
                for child in children:walk(fd,child,(*parts,child),depth+1)
                require(stable(info,os.fstat(fd)),'dados MariaDB mudaram durante prova')
            finally:os.close(fd)
        require(stable(info,os.stat(name,dir_fd=parent,follow_symlinks=False)),'dados MariaDB mudaram durante prova')
    parent=os.open(root.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        require(stable(top,os.stat(root.name,dir_fd=parent,follow_symlinks=False)),'raiz MariaDB mudou durante prova')
        walk(parent,root.name,(),0)
        require(stable(top,os.stat(root.name,dir_fd=parent,follow_symlinks=False)),'raiz MariaDB mudou durante prova')
    finally:os.close(parent)
    require(len(records)>1,'dados MariaDB não inicializados')
    return {'entries':len(records),'sha256':hash_value(records)}

def material(packages,masks,tree):
    require(type(packages) is dict and set(packages)==set(PACKAGES) and
            all(type(v) is str and VERSION.fullmatch(v) for v in packages.values()),'pacotes MariaDB não comprovados')
    require(type(masks) is dict and set(masks)==set(MASKS) and all(v=='masked-inactive' for v in masks.values()),
            'serviços MariaDB não bloqueados')
    require(type(tree) is dict and set(tree)=={'entries','sha256'} and type(tree['entries']) is int
            and 1<tree['entries']<=MAX_ENTRIES and type(tree['sha256']) is str and SHA.fullmatch(tree['sha256']),
            'inventário MariaDB não comprovado')
    return {'version':1,'status':'fresh-prepared','packages':packages,'masks':masks,'data':tree}

def issue(path,*,fresh_before,packages,masks,tree):
    require(fresh_before is True,'preparo MariaDB anterior não comprovado')
    path=Path(path);directory(path.parent)
    value=material(packages,masks,tree)
    journal(path,value,initial=True)
    return value

def verify(path,*,packages,masks,tree):
    path=Path(path);directory(path.parent)
    expected=material(packages,masks,tree)
    require(read_record(path)==expected,'preparo MariaDB mudou ou exige revisão')
    return True


def package_versions(*,runner=subprocess.run):
    values={}
    for package in PACKAGES:
        result=runner(['/usr/bin/dpkg-query','-W','-f=${db:Status-Status}\t${Version}\n',package],
                      check=True,capture_output=True,text=True,timeout=10,env=ENV)
        fields=result.stdout.splitlines()
        require(len(fields)==1,'pacote MariaDB inconclusivo')
        data=fields[0].split('\t')
        require(len(data)==2 and data[0]=='installed' and VERSION.fullmatch(data[1]),'pacote MariaDB não instalado')
        values[package]=data[1]
    return values


def mask_states(*,folder=MASK_DIR,runner=subprocess.run):
    folder=Path(folder);directory(folder)
    values={}
    for name in MASKS:
        path=folder/name;info=path.lstat()
        require(stat.S_ISLNK(info.st_mode) and info.st_uid==os.geteuid() and os.readlink(path)=='/dev/null',
                'máscara MariaDB não comprovada')
        props=('LoadState','ActiveState')
        result=runner(['/usr/bin/systemctl','show',*[f'--property={p}' for p in props],name],
                      check=True,capture_output=True,text=True,timeout=10,env=ENV)
        lines=result.stdout.splitlines()
        require(len(lines)==2 and set(lines)=={'LoadState=masked','ActiveState=inactive'},'serviço MariaDB não bloqueado')
        values[name]='masked-inactive'
    return values


def prove_private_group(mysql,*,group=grp.getgrgid,accounts=pwd.getpwall):
    require(mysql.pw_name=='mysql' and mysql.pw_uid>0 and mysql.pw_gid>0,'identidade MariaDB inválida')
    row=group(mysql.pw_gid)
    require(row.gr_name=='mysql' and row.gr_gid==mysql.pw_gid and set(row.gr_mem)<={'mysql'}
            and all(a.pw_name=='mysql' or a.pw_gid!=mysql.pw_gid for a in accounts()),
            'grupo de dados MariaDB não exclusivo')
    return True


def current(*,packages=package_versions,masks=mask_states,tree=metadata_tree,account=lambda:pwd.getpwnam('mysql'),group_proof=prove_private_group):
    require(os.geteuid()==0,'prova MariaDB exige root')
    mysql=account()
    require(group_proof(mysql) is True,'grupo de dados MariaDB não exclusivo')
    return {'packages':packages(),'masks':masks(),'tree':tree(uid=mysql.pw_uid,gid=mysql.pw_gid,private_group=True)}


def verify_prepared(path=RECEIPT,*,inspect=current):
    # This is read-only. Missing/changed receipt is never minted during
    # activation; only the original fresh package preparation may issue it.
    path=Path(path);directory(path.parent)
    require(os.path.lexists(path),'preparo MariaDB original não comprovado')
    return verify(path,**inspect())

def issue_after_fresh(path,*,fresh_before,planned,inspect=current):
    """Only original fresh APT path may use this entry point."""
    require(fresh_before is True and type(planned) is list,'preparo MariaDB anterior não comprovado')
    path=Path(path);directory(path.parent)
    require(not os.path.lexists(path),'recibo MariaDB anterior exige revisão')
    expected={}
    for name in PACKAGES:
        matches=[row[1] for row in planned if isinstance(row,(list,tuple)) and len(row)==2
                 and isinstance(row[0],str) and row[0].split(':')[0]==name]
        require(len(matches)==1 and type(matches[0]) is str and VERSION.fullmatch(matches[0]),'plano de pacote MariaDB divergente')
        expected[name]=matches[0]
    state=inspect()
    require(type(state) is dict and set(state)=={'packages','masks','tree'} and state['packages']==expected,
            'versões MariaDB instaladas divergem do plano')
    return issue(path,fresh_before=True,**state)
