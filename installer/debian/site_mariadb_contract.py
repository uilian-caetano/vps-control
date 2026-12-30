"""Read-only proof contract for a future shared MariaDB Unix-socket host.

No host mutation or execution; every SQL statement is derived from
validated tenant identities. MariaDB activation is not supported on Lite.
"""
import re
from site_optional_database_plan import MariaDBPlan,MARIADB_MEMORY,MARIADB_SOCKET,PRIVILEGES

SERVICE='vps-control-mariadb.service'
CONFIG='/etc/mysql/mariadb.conf.d/99-vps-control-socket.cnf'
DROP_IN='/etc/systemd/system/vps-control-mariadb.service'  # fixed independent unit, not a vendor drop-in
SOCKET=MARIADB_SOCKET

def require(condition,message):
    if not condition:raise ValueError(message)

def host_config(plan):
    require(type(plan) is MariaDBPlan,'plano MariaDB invalido')
    return plan.config()

def service_drop_in():
    # A dedicated unit avoids vendor dynamic environment/galera startup
    # flags and alias unmasking. Both stock unit and socket stay masked.
    return ('[Unit]\nDescription=VPS Control private MariaDB\nAfter=local-fs.target\n'
            '[Service]\nType=exec\nUser=mysql\nGroup=mysql\n'
            'RuntimeDirectory=vps-control-mariadb\nRuntimeDirectoryMode=0755\n'
            'WorkingDirectory=/var/lib/mysql\n'
            'ExecStart=/usr/sbin/mariadbd --defaults-file=/etc/mysql/mariadb.cnf\n'
            'Environment=\nEnvironment=UMASK=0640\nEnvironmentFile=\nPassEnvironment=\n'
            'UnsetEnvironment=MYSQLD_OPTS _WSREP_NEW_CLUSTER _WSREP_START_POSITION MYSQL_HOME MYSQL_GROUP_SUFFIX UMASK_DIR LD_PRELOAD LD_LIBRARY_PATH\n'
            'MemoryMax='+str(MARIADB_MEMORY)+'M\nTasksMax=64\n'
            'RestrictAddressFamilies=AF_UNIX\nNoNewPrivileges=yes\nCapabilityBoundingSet=\n'
            'ProtectSystem=strict\nProtectHome=yes\nPrivateTmp=yes\nPrivateDevices=yes\n'
            'ReadWritePaths=/var/lib/mysql /run/vps-control-mariadb\n'
            'TimeoutStopSec=60\nRestart=no\n'
            '[Install]\nWantedBy=multi-user.target\n')

def host_queries():
    return (
        "SELECT @@skip_networking,@@socket,@@innodb_buffer_pool_size,@@max_connections,@@local_infile;",
        "SELECT PLUGIN_NAME,PLUGIN_STATUS FROM information_schema.PLUGINS WHERE PLUGIN_NAME='unix_socket';",
        "SELECT User,Host FROM mysql.user WHERE Host <> 'localhost' ORDER BY User,Host;",
    )

def verify_host(rows,*,memory_max,tcp_free):
    require(type(tcp_free) is bool and tcp_free and type(memory_max) is int and memory_max==MARIADB_MEMORY*1024*1024,'limite ou listeners MariaDB divergentes')
    return verify_host_sql(rows,expected_socket=SOCKET)

def verify_host_sql(rows,*,expected_socket):
    require(isinstance(rows,(list,tuple)) and len(rows)==3,'prova MariaDB invalida')
    settings,plugins,external=rows
    require(settings==[('1',expected_socket,str(64*1024*1024),'25','0')],'configuracao efetiva MariaDB divergente')
    require(plugins==[('unix_socket','ACTIVE')],'plugin socket nao comprovado')
    # No nonlocal accounts or anonymous remote users.
    require(external==[],'conta MariaDB nao local')
    return True

def tenant_queries(plan):
    require(type(plan) is MariaDBPlan,'plano MariaDB invalido')
    name=plan.user;db=plan.database;grantee=plan.account
    # Exact literals from constrained slugs, no user SQL or wildcards.
    quoted_grantee="'"+grantee.replace("'","''")+"'"
    return (
        f"SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='{db}';",
        f"SHOW CREATE USER {grantee};",
        f"SHOW GRANTS FOR {grantee};",
        f"SELECT TABLE_SCHEMA,PRIVILEGE_TYPE,IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES WHERE GRANTEE={quoted_grantee} ORDER BY TABLE_SCHEMA,PRIVILEGE_TYPE;",
        f"SELECT User,Host,plugin,max_user_connections FROM mysql.user WHERE User='{name}' ORDER BY Host;",
    )

def verify_tenant(plan,rows):
    require(type(plan) is MariaDBPlan and isinstance(rows,(tuple,list)) and len(rows)==5,'prova de tenant MariaDB invalida')
    schemas,creation,grants,privileges,accounts=rows
    require(schemas==[(plan.database,)] and accounts==[(plan.user,'localhost','unix_socket','2')],'schema ou conta MariaDB divergente')
    require(isinstance(creation,list) and len(creation)==1 and isinstance(creation[0],tuple) and len(creation[0]) in (1,2) and isinstance(creation[0][-1],str),'criacao MariaDB inconclusiva')
    if len(creation[0])==2:require(creation[0][0]==plan.account,'conta SHOW CREATE divergente')
    def normalize(value):return value.replace(f'`{plan.user}`@`localhost`',plan.account)
    # Only one auth plugin, no password, alternatives, role or external map.
    prefix=f"CREATE USER {plan.account} IDENTIFIED VIA unix_socket WITH MAX_USER_CONNECTIONS 2"
    require(normalize(creation[0][-1])==prefix,'autenticacao MariaDB divergente')
    require(isinstance(privileges,list) and len(privileges)==len(PRIVILEGES)
            and set(privileges)=={(plan.database,p,'NO') for p in PRIVILEGES},'privilegios MariaDB divergentes')
    require(isinstance(grants,list) and len(grants)==2 and all(isinstance(x,tuple) and len(x)==1 and isinstance(x[0],str) for x in grants),'grants MariaDB inconclusivos')
    usage=f"GRANT USAGE ON *.* TO {plan.account} IDENTIFIED VIA unix_socket WITH MAX_USER_CONNECTIONS 2"
    actual={normalize(row[0]) for row in grants};require(usage in actual,'permissoes globais MariaDB divergentes')
    other=next(x for x in actual if x!=usage)
    ending=f" ON `{plan.database}`.* TO {plan.account}"
    require(other.startswith('GRANT ') and other.endswith(ending),'escopo GRANT MariaDB divergente')
    values=other[len('GRANT '):-len(ending)].split(', ')
    require(len(values)==len(PRIVILEGES) and set(values)==set(PRIVILEGES),'privilegios ou delegacao MariaDB divergentes')
    return True
