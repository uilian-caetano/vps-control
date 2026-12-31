"""Real MariaDB and Redis socket/UID checks in disposable Debian CI only.

Never run against installed host services or real tenant data. The test
starts independent foreground processes with temporary configuration and
database files, never enables units or opens external listeners.
"""
import os,pwd,socket,subprocess,sys,tempfile,time
from contextlib import ExitStack
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_specs import SiteSpec
from site_optional_database_plan import MariaDBPlan,RedisPlan,MARIADB_SOCKET,MARIADB_PID
from site_mariadb_contract import host_queries,tenant_queries,verify_host_sql,verify_tenant,CONFIG as MANAGED_CONFIG,SERVICE,service_drop_in,host_config
from site_mariadb_inventory import baseline,tenant_record,verify_inventory
from site_mariadb_runtime import verify_socket
from site_mariadb_vendor import prove_vendor
from site_mariadb_tenant_maintenance import material,create_transaction,ddl
from site_mariadb_inventory import digest
from site_hosting_transaction import journal
from site_hosting_tls_transaction import read_record
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_backup_keyring_smoke import smoke as keyring_smoke
from site_mariadb_prepared import metadata_tree,package_versions,issue,verify,prove_private_group
from site_publication_plan import PublicationTarget

ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent'}

def require(ok,message):
    if not ok:raise RuntimeError(message)

def run(*args,success=True,timeout=25):
    result=subprocess.run(args,capture_output=True,text=True,timeout=timeout,env=ENV)
    if success is not None:
        require((result.returncode==0)==success,'unexpected fixture command result: '+Path(args[0]).name+' '+result.stderr[:250])
    return result

def uid(site):
    return pwd.getpwnam(site.user)

def stop(process):
    if process.poll() is None:
        process.terminate()
        try:process.wait(timeout=15)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)

def start(stack,args,ready,*,as_user=None,cwd=None):
    options={}
    if as_user is not None:
        options.update(user=as_user.pw_uid,group=as_user.pw_gid,extra_groups=[])
    process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=ENV,cwd=cwd,**options)
    stack.callback(stop,process)
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        require(process.poll() is None,'fixture service exited: '+Path(args[0]).name)
        if ready():return process
        time.sleep(.25)
    raise RuntimeError('fixture socket not ready: '+Path(args[0]).name)

def tcp_closed(port):
    with socket.socket() as client:
        client.settimeout(.3)
        require(client.connect_ex(('127.0.0.1',port))!=0,'unexpected TCP listener')

def mariadb(stack,root,a,b):
    mysql=pwd.getpwnam('mysql')
    data=root/'mysql-data';data.mkdir(mode=0o700);os.chown(data,mysql.pw_uid,mysql.pw_gid)
    runtime=root/'mysql-run';runtime.mkdir(mode=0o755);os.chown(runtime,mysql.pw_uid,mysql.pw_gid)
    sock=str(runtime/'mysql.sock')
    conf=root/'mariadb.cnf'
    conf.write_text(a.config().replace(MARIADB_SOCKET,sock)+f'datadir={data}\npid-file={runtime}/server.pid\n')
    conf.chmod(0o644)
    run('/usr/bin/mariadb-install-db','--no-defaults','--user=mysql','--datadir='+str(data),
        '--auth-root-authentication-method=socket','--skip-test-db',timeout=75)
    # Prove the actual freshly initialized Debian datadir metadata; the
    # fixture is not systemd, so mask values here are explicitly synthetic.
    # Output metadata categories only for the disposable freshly initialized
    # fixture, not production names, credentials, or data. This identifies
    # the packaged mode/owner if an unsupported shape is encountered.
    require(prove_private_group(mysql),'fixture mysql group not private')
    from collections import Counter
    import stat
    print('Synthetic MariaDB metadata modes:',dict(Counter(
        (str(oct(stat.S_IMODE(x.lstat().st_mode))), 'dir' if x.is_dir() else 'file',
        x.lstat().st_uid,x.lstat().st_gid) for x in data.rglob('*'))),flush=True)
    meta=metadata_tree(data,uid=mysql.pw_uid,gid=mysql.pw_gid,private_group=True)
    receipt=root/'prepared.json'
    fields={'packages':package_versions(),'masks':{'mariadb.service':'masked-inactive','mariadb.socket':'masked-inactive'},'tree':meta}
    issue(receipt,fresh_before=True,**fields)
    require(verify(receipt,**{**fields,'tree':metadata_tree(data,uid=mysql.pw_uid,gid=mysql.pw_gid,private_group=True)}),'fresh MariaDB receipt mismatch')
    print('OK fresh MariaDB metadata receipt (synthetic masks; disposable data only).',flush=True)

    def sql(plan=None,query='SELECT 1;',success=True,login=None):
        name='root' if plan is None else plan.user
        args=['/usr/bin/mariadb','--no-defaults','--protocol=socket','--socket='+sock,'--user='+ (login or name),'--batch','--skip-column-names','--execute',query]
        if plan is not None:args=['/usr/sbin/runuser','-u',plan.user,'--',*args]
        return run(*args,success=success)
    start(stack,['/usr/sbin/mariadbd','--defaults-file='+str(conf),'--user=mysql'],lambda:sql(success=None).returncode==0)
    tcp_closed(3306)
    require(verify_socket(Path(sock),uid=mysql.pw_uid,gid=mysql.pw_gid),"MariaDB fixture socket ownership/mode mismatch")
    print("MariaDB fixture socket metadata verified",flush=True)
    def rows(query):
        return [tuple(line.split("\t")) for line in sql(query=query).stdout.splitlines()]
    host=[rows(query) for query in host_queries()]
    # Only disposable test socket differs from the production constant.
    print("MariaDB fixture host proof:",host,flush=True)
    require(verify_host_sql(host,expected_socket=sock),"host SQL contract mismatch")
    def full_inventory():
        return ([v[0] for v in rows("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA ORDER BY SCHEMA_NAME;")],
                rows("SELECT User,Host FROM mysql.user ORDER BY User,Host;"))
    schemas,accounts=full_inventory()
    print("MariaDB fixture baseline:",schemas,accounts,flush=True)
    base=baseline(schemas,accounts);records=[]
    for index,plan in enumerate((a,b),1):
        # Same transaction and fixed DDL executor used in the root adapter;
        # only fixture identity, socket, protection proof and private journal
        # paths differ. No real installed systemd/runtime boundary is implied.
        identity=uid(plan.site)
        target=PublicationTarget(index,100,plan.site,(plan.site.domain,),'php')
        pair={'active':236,'rollback':235}
        services={'fixture':'disposable'}
        value=material(target,(identity.pw_uid,identity.pw_gid),pair,base,records,*full_inventory(),services)
        job=str(uuid.uuid4())
        marker=root/('tenant-'+str(index)+'.json');log=root/('transaction-'+str(index)+'.json')
        def fixture_runner(args,**kwargs):
            require(args.count('--socket='+MARIADB_SOCKET)==1,'fixture SQL socket argument missing')
            args=[('--socket='+sock) if x=='--socket='+MARIADB_SOCKET else x for x in args]
            return subprocess.run(args,**kwargs)
        class TenantFixture:
            def before(self,v):
                return material(target,(identity.pw_uid,identity.pw_gid),pair,base,records,*full_inventory(),services)==v
            def objects(self):return full_inventory()
            def protected(self,v):return verify_host_sql([rows(q) for q in host_queries()],expected_socket=sock)
            def record(self,r,*,initial):journal(log,r,initial=initial)
            def ddl(self,p,i):return ddl(p,i,runner=fixture_runner)
            def tenant_proof(self,p):return verify_tenant(p,[rows(q) for q in tenant_queries(p)])
            def commit(self,r):journal(marker,r,initial=True);return read_record(marker)==r
            def complete(self,v):
                return read_record(marker)==v['target'] and verify_inventory(base,records+[v['target']],*full_inventory())==350
        row=create_transaction(TenantFixture(),target,value,job,digest(value),confirmed=True,snapshot=True)
        require(read_record(log)['phase']=='done' and row==value['target'],'tenant transaction incomplete')
        print('OK journaled tenant creation via real disposable SQL.',flush=True)
        proof=[rows(query) for query in tenant_queries(plan)]
        print("MariaDB fixture tenant proof:",proof,flush=True)
        require(verify_tenant(plan,proof),"tenant SQL contract mismatch")
        # Prove the exact inspection rejects a widened privilege, then
        # restore only the synthetic tenant permission in this fixture.
        sql(query=f"GRANT PROCESS ON *.* TO {plan.account};")
        try:
            verify_tenant(plan,[rows(query) for query in tenant_queries(plan)])
        except ValueError:pass
        else:raise RuntimeError("unexpected global privilege passed proof")
        sql(query=f"REVOKE PROCESS ON *.* FROM {plan.account};")
        require(verify_tenant(plan,[rows(query) for query in tenant_queries(plan)]),"restored fixture proof mismatch")
        records.append(row)
        schemas,accounts=full_inventory()
        require(verify_inventory(base,records,schemas,accounts)==350,"shared MariaDB inventory mismatch")
        sql(plan,f'CREATE TABLE `{plan.database}`.items (value INT NOT NULL); INSERT INTO `{plan.database}`.items VALUES (42);')
        require(sql(plan,f'SELECT value FROM `{plan.database}`.items;').stdout.strip()=='42','own DB data mismatch')
        # PHP/PDO proves local socket authentication as the real UID.
        code='''$p=new PDO('mysql:unix_socket='.$argv[1].';dbname='.$argv[2],$argv[3],'',[PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION]);echo $p->query('SELECT value FROM items')->fetchColumn();'''
        require(run('/usr/sbin/runuser','-u',plan.user,'--','/usr/bin/php8.4','-r',code,sock,plan.database,plan.user).stdout=='42','PDO MariaDB socket mismatch')
    sql(a,f'SELECT value FROM `{b.database}`.items;',success=False)
    sql(b,f'SELECT value FROM `{a.database}`.items;',success=False)
    sql(a,login=b.user,success=False)
    sql(a,login='root',success=False)
    sql(a,'SELECT * FROM mysql.user;',success=False)
    sql(a,'CREATE USER \'unexpected\'@\'localhost\';',success=False)
    require(sql(query='SELECT @@skip_networking;').stdout.strip()=='1','MariaDB networking enabled')
    print('OK MariaDB real: PHP/PDO, dois UIDs, banco literal, recusa cruzada e sem TCP.',flush=True)

def redis(stack,root,a,b):
    sockets={}
    for p in (a,b):
        user=uid(p.site);folder=root/p.name;folder.mkdir(mode=0o700);os.chown(folder,user.pw_uid,user.pw_gid)
        path=str(folder/'redis.sock');sockets[p.site.slug]=path
        conf=root/(p.name+'.conf');conf.write_text(p.redis_config().replace(p.socket,path));conf.chmod(0o644)
        def ready():
            if not Path(path).is_socket():return False
            return run('/usr/sbin/runuser','-u',p.site.user,'--','/usr/bin/redis-cli','-s',path,'PING',success=None).stdout.strip()=='PONG'
        start(stack,['/usr/bin/redis-server',str(conf)],ready,as_user=user,cwd=folder)
    def command(plan,*args,other=None):
        return run('/usr/sbin/runuser','-u',plan.site.user,'--','/usr/bin/redis-cli','--raw','-s',sockets[(other or plan).site.slug],*args,success=None)
    for p,value in ((a,'alpha'),(b,'beta')):
        require(command(p,'SET','fixture',value).stdout.strip()=='OK','Redis SET refused')
        require(command(p,'GET','fixture').stdout.strip()==value,'Redis GET mismatch')
        for cmd in (('CONFIG','GET','*'),('FLUSHALL',),('EVAL','return 1','0'),('ACL','LIST')):
            result=command(p,*cmd)
            require('NOPERM' in result.stdout+result.stderr,'admin Redis command accepted')
    require(command(a,'GET','fixture',other=b).returncode!=0,'cross site Redis socket opened')
    require(command(b,'GET','fixture',other=a).returncode!=0,'cross site Redis socket opened')
    require(command(a,'GET','fixture').stdout.strip()=='alpha' and command(b,'GET','fixture').stdout.strip()=='beta','cache not isolated')
    tcp_closed(6379)
    print('OK Redis real: socket por UID, cache separado, comandos administrativos recusados e sem TCP.',flush=True)

def smoke():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VPS_CONTROL_CI_DISPOSABLE')=='1'
            and os.geteuid()==0 and Path('/.dockerenv').exists()
            and Path('/proc/1/comm').read_text().strip()!='systemd','disposable CI container required')
    tcp_closed(3306);tcp_closed(6379)
    # No service activation or authentic receipt in this disposable fixture.
    # Actual package filesystem proof, excluding any user data.
    try:
        proof=prove_vendor()
    except Exception:
        # Synthetic package names/modes only, never configuration contents.
        import stat
        for p in sorted(Path('/etc/mysql').rglob('*')):
            i=p.lstat()
            ownership=run('/usr/bin/dpkg-query','-S',str(p),success=None)
            print('Fixture config metadata:',str(p),oct(stat.S_IMODE(i.st_mode)),i.st_uid,
                  'link' if p.is_symlink() else 'dir' if p.is_dir() else 'file',
                  'package='+ownership.stdout.strip() if ownership.returncode==0 else 'generated/unowned',flush=True)
        raise
    require(proof['entries']>0 and len(proof['sha256'])==64,'vendor package identity missing')
    print('OK packaged MariaDB configuration proof (read-only).',flush=True)
    # Disposable package fixture only: verify dedicated unit syntax and
    # effective options of exact candidate configuration without startup.
    cfg=Path(MANAGED_CONFIG);require(not os.path.lexists(cfg),'unexpected fixture config')
    body=host_config(MariaDBPlan(SiteSpec('dbproof','dbproof.example.net'))).encode('ascii')
    with cfg.open('xb') as stream:stream.write(body)
    cfg.chmod(0o644)
    try:
        require(prove_vendor(candidate=True)==proof,'vendor candidate altered package identity')
        options=run('/usr/sbin/mariadbd','--defaults-file=/etc/mysql/mariadb.cnf','--print-defaults').stdout.split()
        require('--skip-networking' in options and '--socket='+MARIADB_SOCKET in options
                and '--pid-file='+MARIADB_PID in options and '--max_connections=25' in options and '--local_infile=0' in options,
                'dedicated candidate effective options missing')
        with tempfile.TemporaryDirectory(prefix='cdns-unit-',dir='/run') as name:
            path=Path(name)/SERVICE;path.write_text(service_drop_in())
            run('/usr/bin/systemd-analyze','verify','--man=no',str(path),timeout=25)
        print('OK dedicated MariaDB unit syntax and package configuration (no service start).',flush=True)
    finally:
        require(cfg.is_file() and not cfg.is_symlink() and cfg.read_bytes()==body,'fixture candidate changed')
        cfg.unlink()
    require(prove_vendor()==proof,'vendor proof after fixture candidate mismatch')
    a=SiteSpec('dbproofa','dbproofa.test',local=True);b=SiteSpec('dbproofb','dbproofb.test',local=True)
    with ExitStack() as stack:
        directory=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='cdns-db-proof-',dir='/run')))
        directory.chmod(0o755)
        for site in (a,b):
            try:uid(site)
            except KeyError:pass
            else:raise RuntimeError('fixture identity exists')
            run('/usr/sbin/useradd','--system','--user-group','--no-create-home','--shell','/usr/sbin/nologin',site.user)
            stack.callback(run,'/usr/sbin/userdel',site.user)
        keyring_smoke(a.user)
        mariadb(stack,directory,MariaDBPlan(a),MariaDBPlan(b))
        redis(stack,directory,RedisPlan(a),RedisPlan(b))

if __name__=='__main__':smoke()
