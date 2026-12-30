"""Read-only packaged MariaDB configuration proof before fresh activation.

The caller must hold the component/site/update locks and verify the original
fresh APT receipt first. Root-owned package metadata is the trust boundary;
this cannot establish integrity against an administrator with root access.
No services, masks, packages, sockets or database contents are modified.
"""
import hashlib,os,stat,subprocess
from pathlib import Path
from site_hosting_transaction import require
from site_mariadb_prepared import hash_value
from site_mariadb_runtime import VENDOR

PACKAGES=('mariadb-server','mariadb-server-core','mariadb-client','mariadb-client-core','mariadb-common','mysql-common')
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent'}
MAX_ENTRIES=256
MAX_FILE=256*1024
CONFIG=Path('/etc/mysql')
LINKS={Path('/etc/mysql/my.cnf'):'/etc/alternatives/my.cnf',
       Path('/etc/alternatives/my.cnf'):'/etc/mysql/mariadb.cnf'}
UNIT_DIR=Path('/usr/lib/systemd/system')
FOLDERS=('mariadb.service.d','mysql.service.d','mysqld.service.d')

def package_paths(*,runner=subprocess.run):
    paths=set()
    for package in PACKAGES:
        # dpkg-query -L several packages emits separator lines; one package
        # per invocation keeps a strict path-only result, no arbitrary skip.
        result=runner(['/usr/bin/dpkg-query','-L',package],check=True,capture_output=True,text=True,timeout=15,env=ENV)
        require(len(result.stdout)<=1024*1024,'inventário de pacote extenso')
        for line in result.stdout.splitlines():
            p=Path(line)
            require(line.startswith('/') and not any(c in line for c in ('\x00','\r')) and '..' not in p.parts,
                    'caminho de pacote inconclusivo')
            paths.add(p)
        require(len(paths)<=16384,'inventário de pacotes extenso')
    require(VENDOR in paths and CONFIG/'mariadb.cnf' in paths,'arquivos do pacote MariaDB não comprovados')
    return paths

def package_unmodified(*,runner=subprocess.run):
    result=runner(['/usr/bin/dpkg','--verify',*PACKAGES],check=True,capture_output=True,text=True,timeout=30,env=ENV)
    require(not result.stdout.strip() and not result.stderr.strip(),'arquivos de pacote MariaDB modificados')
    return True

def generated_client_config(data):
    # The Debian maintainer postinst generates this legacy client file, not
    # a dpkg-owned conffile. Accept only two local root socket client groups,
    # exactly these keys; no includes, password, host override or executable
    # configuration. See Debian maintainer's fresh-install proof #1056395.
    try:lines=data.decode('ascii').splitlines()
    except UnicodeError:require(False,'configuração gerada MariaDB inválida')
    values=[];group=None
    for line in lines:
        line=line.strip()
        if not line or line.startswith('#'):continue
        if line in ('[client]','[mysql_upgrade]'):
            group=line;values.append((group,));continue
        require(group is not None and line.count('=')==1,'configuração gerada MariaDB inválida')
        key,value=map(str.strip,line.split('=',1));values.append((group,key,value))
    require(values==[('[client]',),('[client]','host','localhost'),('[client]','user','root'),
                     ('[mysql_upgrade]',),('[mysql_upgrade]','host','localhost'),('[mysql_upgrade]','user','root')],
            'configuração gerada MariaDB divergente')
    return True

def tree_proof(allowed,*,base=Path('/'),owner=0,candidate=False):
    """Alternate base and owner used only for isolated filesystem fixtures."""
    root=Path(base)
    require(root.is_absolute() and root.resolve()==root and type(allowed) is set and len(allowed)<=16384,
            'inventário de pacote inválido')
    rows=[]
    def stable(i):return (i.st_dev,i.st_ino,i.st_mode,i.st_uid,i.st_gid,i.st_size,i.st_mtime_ns,i.st_ctime_ns)
    def path(relative):return root/str(relative).lstrip('/')
    def metadata(relative):
        p=path(relative);i=p.lstat()
        require(i.st_uid==owner and not stat.S_IMODE(i.st_mode)&0o7022,'metadados de configuração MariaDB inseguros')
        return p,i
    def parents(relative):
        for parent in reversed(relative.parents):
            if parent==Path('/'):continue
            p,i=metadata(parent)
            require(stat.S_ISDIR(i.st_mode) and p.resolve()==p,'diretório de configuração não canônico')
    def file(relative):
        from site_mariadb_contract import CONFIG as candidate_path
        from site_mariadb_host_transaction import CONFIG as managed_body
        managed=candidate is True and relative==Path(candidate_path)
        generated=relative==CONFIG/'debian.cnf'
        require(relative in allowed or generated or managed,'arquivo MariaDB fora do pacote')
        p,i=metadata(relative)
        if generated:require(stat.S_IMODE(i.st_mode)==0o600 and i.st_size<=4096,'configuração gerada MariaDB insegura')
        require(stat.S_ISREG(i.st_mode) and i.st_nlink==1 and 0<i.st_size<=MAX_FILE,
                'arquivo de configuração MariaDB inseguro')
        fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            before=os.fstat(fd)
            require(stable(before)==stable(i),'arquivo MariaDB mudou')
            with os.fdopen(os.dup(fd),'rb') as handle:data=handle.read(MAX_FILE+1)
            after=os.fstat(fd);require(len(data)==i.st_size and stable(before)==stable(after),'arquivo MariaDB mudou')
            if managed:
                expected=managed_body.encode('ascii')
                require(data==expected and stat.S_IMODE(i.st_mode)==0o644,'configuração candidata MariaDB mudou')
                return
            if generated:require(generated_client_config(data),'configuração gerada MariaDB divergente')
            rows.append([str(relative),'file',stat.S_IMODE(i.st_mode),hashlib.sha256(data).hexdigest()])
        finally:os.close(fd)
    def symlink(relative):
        p=path(relative);i=p.lstat()
        require(relative in LINKS and stat.S_ISLNK(i.st_mode) and i.st_uid==owner
                and os.readlink(p)==LINKS[relative],'link MariaDB não reconhecido')
        rows.append([str(relative),'link',LINKS[relative]])
    def scan(relative,depth=0):
        require(depth<=4 and len(rows)<MAX_ENTRIES,'configuração MariaDB extensa')
        p=path(relative);i=p.lstat()
        if stat.S_ISLNK(i.st_mode):symlink(relative);return
        if stat.S_ISDIR(i.st_mode):
            p,i=metadata(relative)
            require(relative in allowed and p.resolve()==p,'diretório MariaDB fora do pacote')
            rows.append([str(relative),'dir',stat.S_IMODE(i.st_mode)])
            children=sorted(p.iterdir())
            require(len(children)+len(rows)<=MAX_ENTRIES,'configuração MariaDB extensa')
            for child in children:scan(relative/child.name,depth+1)
            require(stable(i)==stable(p.lstat()),'diretório MariaDB mudou')
        else:file(relative)
    parents(CONFIG);scan(CONFIG)
    parents(Path('/etc/alternatives/my.cnf'));symlink(Path('/etc/alternatives/my.cnf'))
    parents(VENDOR);file(VENDOR)
    for name in FOLDERS:
        rel=UNIT_DIR/name
        if os.path.lexists(path(rel)):scan(rel)
    require(any(row[0]==str(CONFIG/'mariadb.cnf') and row[1]=='file' for row in rows)
            and any(row[0]==str(CONFIG/'my.cnf') and row[1]=='link' for row in rows),
            'configuração principal MariaDB não comprovada')
    return {'entries':len(rows),'sha256':hash_value(rows)}

def prove_vendor(*,inventory=package_paths,unchanged=package_unmodified,proof=tree_proof,candidate=False):
    require(os.geteuid()==0 and unchanged() is True,'pacotes MariaDB não comprovados')
    return proof(inventory(),candidate=candidate)
