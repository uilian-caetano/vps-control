"""Root read-only MariaDB runtime proof for managed host and tenant records.

No SQL write, daemon change, package installation or arbitrary SQL endpoint.
Caller must establish maintenance locks and trusted inventory identity.
"""
import os,pwd,grp,re,stat,subprocess
from pathlib import Path
from site_specs import SiteSpec
from site_mariadb_deadline import timeout as bounded_timeout,guard as budget_guard
from site_optional_database_plan import MariaDBPlan,MARIADB_MEMORY,MARIADB_SOCKET,MARIADB_PID
from site_mariadb_contract import CONFIG,DROP_IN,SERVICE,host_config,service_drop_in,host_queries,tenant_queries,verify_host,verify_tenant
from site_mariadb_inventory import baseline,tenant_record,verify_inventory
from site_hosting_transaction import directory,check_file,require
from site_hosting_tls_transaction import read_record
from site_optional_database_inventory import no_public_database_ports
from site_publication_inventory import snapshot
from provision_site_account import manifest_path,read_manifest,verify

ROOT=Path('/var/lib/vps-control-hosting/mariadb')
HOST=ROOT/'host.json'
TENANTS=ROOT/'tenants'
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent'}
SLUG=re.compile(r'[a-z][a-z0-9-]{1,18}[a-z0-9]\Z')
VENDOR=Path('/usr/lib/systemd/system/mariadb.service')
MAX_OUTPUT=65536

def require_root():
    require(os.geteuid()==0,'prova MariaDB exige root')

def _rows(query):
    # Only internal contract methods call this function with fixed SELECT/SHOW
    # strings; no API accepts SQL, paths, credentials or connection flags.
    require_root();require(isinstance(query,str) and len(query)<=1024 and query.endswith(';')
                         and query.startswith(('SELECT ','SHOW CREATE USER ','SHOW GRANTS FOR ')),'consulta MariaDB invalida')
    cmd=['/usr/bin/mariadb','--no-defaults','--protocol=socket','--socket='+MARIADB_SOCKET,'--user=root',
         '--batch','--skip-column-names','--execute',query]
    result=subprocess.run(cmd,check=True,capture_output=True,text=True,timeout=bounded_timeout(10),env=ENV)
    require(len(result.stdout.encode('utf-8'))<=MAX_OUTPUT,'prova MariaDB extensa')
    return [tuple(line.split('\t')) for line in result.stdout.splitlines()]

UNIT_PROPERTIES=('LoadState','ActiveState','UnitFileState','FragmentPath','DropInPaths','MemoryMax','TasksMax',
                 'RestrictAddressFamilies','Names','User','Group','ExecStart','Environment','EnvironmentFiles','MainPID')

def _unit():
    result=subprocess.run(['/usr/bin/systemctl','show','--all',*[f'--property={p}' for p in UNIT_PROPERTIES],SERVICE],
                         check=True,capture_output=True,text=True,timeout=bounded_timeout(10),env=ENV)
    require(len(result.stdout)<=16384,'unidade MariaDB extensa')
    lines=result.stdout.splitlines()
    require(all('=' in line for line in lines),'unidade MariaDB inconclusiva')
    pairs=[line.split('=',1) for line in lines];values=dict(pairs)
    # systemctl 257 on Debian 13 omits EnvironmentFiles even with --all
    # when the typed D-Bus array is empty. Prove that property independently
    # using the exact service object, never infer it from omitted output.
    require(len(pairs)==len(values) and set(values) in (set(UNIT_PROPERTIES),set(UNIT_PROPERTIES)-{'EnvironmentFiles'}),
            'unidade MariaDB inconclusiva')
    require(not values.get('EnvironmentFiles'),'arquivo de ambiente MariaDB divergente')
    bus=subprocess.run(['/usr/bin/busctl','--system','get-property','org.freedesktop.systemd1',
                        '/org/freedesktop/systemd1/unit/vps_2dcontrol_2dmariadb_2eservice',
                        'org.freedesktop.systemd1.Service','EnvironmentFiles'],
                       check=True,capture_output=True,text=True,timeout=bounded_timeout(10),env=ENV)
    require(bus.stdout=='a(sb) 0\n','arquivo de ambiente MariaDB não comprovado')
    values['EnvironmentFiles']=''
    return values

def verify_unit(values,*,active=True):
    require(type(values) is dict and set(values)==set(UNIT_PROPERTIES)
            and values['LoadState']=='loaded' and values['ActiveState']==('active' if active else 'inactive')
            and values['UnitFileState'] in (('enabled',) if active else ('enabled','disabled'))
            and values['FragmentPath']==DROP_IN and not values['DropInPaths']
            and values['Names'].split()==[SERVICE] and values['User']=='mysql' and values['Group']=='mysql'
            and values['MemoryMax']==str(MARIADB_MEMORY*1024*1024)
            and values['TasksMax']=='64' and values['RestrictAddressFamilies'].split()==['AF_UNIX']
            and values['Environment']=='UMASK=0640' and not values['EnvironmentFiles']
            and values['MainPID'].isdigit() and (int(values['MainPID'])>0 if active else values['MainPID']=='0')
            and values['ExecStart'].count('path=')==1 and values['ExecStart'].count('argv[]=')==1
            and re.search(r'(?<!\S)path=/usr/sbin/mariadbd\s*;',values['ExecStart'])
            and re.search(r'(?<!\S)argv\[\]=/usr/sbin/mariadbd --defaults-file=/etc/mysql/mariadb\.cnf\s*;',values['ExecStart']),
            'configuracao systemd MariaDB divergente')
    return True

def verify_socket(path=Path(MARIADB_SOCKET),*,uid=None,gid=None):
    path=Path(path);uid=pwd.getpwnam('mysql').pw_uid if uid is None else uid;gid=grp.getgrnam('mysql').gr_gid if gid is None else gid
    parent=path.parent.lstat();info=path.lstat()
    require(path.parent.resolve()==path.parent and stat.S_ISDIR(parent.st_mode) and parent.st_uid==uid and parent.st_gid==gid
            and stat.S_IMODE(parent.st_mode)==0o755 and stat.S_ISSOCK(info.st_mode) and info.st_uid==uid and info.st_gid==gid
            and stat.S_IMODE(info.st_mode)==0o777,'socket MariaDB inseguro ou inacessivel')
    return True

def verify_pid(main_pid,path=Path(MARIADB_PID),*,uid=None,gid=None):
    """PID file must be in the private runtime, owned by mysql and match systemd."""
    require(type(main_pid) is int and main_pid>0,'PID MariaDB inconclusivo')
    path=Path(path);uid=pwd.getpwnam('mysql').pw_uid if uid is None else uid;gid=grp.getgrnam('mysql').gr_gid if gid is None else gid
    parent=path.parent.lstat()
    require(path.parent.resolve()==path.parent and stat.S_ISDIR(parent.st_mode)
            and parent.st_uid==uid and parent.st_gid==gid and stat.S_IMODE(parent.st_mode)==0o755,
            'runtime MariaDB inseguro')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==uid and info.st_gid==gid and info.st_nlink==1
                and not info.st_mode&0o022 and 1<=info.st_size<=32,'arquivo PID MariaDB inseguro')
        require(os.read(fd,33)==(str(main_pid)+'\n').encode('ascii'),'PID MariaDB divergente')
    finally:os.close(fd)
    return True

def all_objects(query=_rows):
    schemas=query("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA ORDER BY SCHEMA_NAME;")
    accounts=query("SELECT User,Host FROM mysql.user ORDER BY User,Host;")
    require(all(isinstance(row,tuple) and len(row)==1 for row in schemas),'schemas MariaDB inconclusivos')
    return [row[0] for row in schemas],accounts

def verified_host(*,query=_rows,unit=_unit,ports=no_public_database_ports,socket_check=verify_socket,pid_check=verify_pid,file_check=check_file):
    budget_guard()
    # Plan config does not depend on customer identity.
    plan=MariaDBPlan(SiteSpec('dbproof','dbproof.example.net'))
    file_check(Path(CONFIG),host_config(plan).encode('ascii'));file_check(Path(DROP_IN),service_drop_in().encode('ascii'))
    values=unit();verify_unit(values);require(socket_check() is True,'socket MariaDB nao comprovado')
    require(pid_check(int(values['MainPID'])) is True,'PID MariaDB nao comprovado')
    return verify_host([query(q) for q in host_queries()],memory_max=int(values['MemoryMax']),tcp_free=ports())

def verify_managed(db,*,host=HOST,tenants=TENANTS,query=_rows,host_proof=verified_host,tenant_proof=verify_tenant):
    require_root();host,tenants=Path(host),Path(tenants)
    directory(host.parent,private=True);directory(tenants,private=True)
    marker=read_record(host)
    require(set(marker)=={'version','status','baseline'} and type(marker['version']) is int and marker['version']==1
            and marker['status']=='active','host MariaDB nao comprovado')
    base=marker['baseline'];require(host_proof() is True,'host MariaDB divergente')
    files=sorted(tenants.iterdir());require(len(files)<=100,'inventario MariaDB extenso')
    records=[]
    for path in files:
        budget_guard()
        require(path.name.endswith('.json') and SLUG.fullmatch(path.stem),'registro MariaDB desconhecido')
        slug=path.stem;target,state,_=snapshot(db,slug)
        require(state=='active' and not target.site.local,'site MariaDB nao ativo')
        manifest=read_manifest(manifest_path(slug));verify(target.site,manifest);user=pwd.getpwnam(target.site.user)
        expected=tenant_record(target,(user.pw_uid,user.pw_gid));value=read_record(path)
        require(value==expected,'identidade MariaDB divergente')
        plan=MariaDBPlan(target.site);require(tenant_proof(plan,[query(q) for q in tenant_queries(plan)]) is True,'tenant MariaDB divergente')
        records.append(value)
    schemas,accounts=all_objects(query)
    return verify_inventory(base,records,schemas,accounts)
