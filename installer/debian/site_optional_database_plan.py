"""Pure, fail-closed plan for optional tenant databases on managed Debian 13.

No connection, package installation, service activation, SQL execution,
credentials, or file writes. A future root adapter must prove the host
service, site UID, inventory, configured resource budget and rollback.
"""
from dataclasses import dataclass
import re
from site_specs import SiteSpec

MARIADB_MEMORY=350
REDIS_MEMORY=64
REDIS_CACHE=32
MIN_RESERVE=192
MAX_SITES=100
MARIADB_SOCKET='/run/vps-control-mariadb/mariadb.sock'
MARIADB_PID='/run/vps-control-mariadb/mariadb.pid'
# No global, FILE, PROCESS, GRANT OPTION, CREATE USER or administrative rights.
PRIVILEGES=('SELECT','INSERT','UPDATE','DELETE','CREATE','ALTER','INDEX','DROP','REFERENCES','CREATE TEMPORARY TABLES','LOCK TABLES','CREATE VIEW','SHOW VIEW')


def site_identity(site):
    if type(site) is not SiteSpec or not re.fullmatch(r'vps-site-[a-z][a-z0-9-]{1,18}[a-z0-9]',site.user):
        raise ValueError('identidade de banco invalida')
    return site.user


@dataclass(frozen=True)
class MariaDBPlan:
    site:SiteSpec

    def __post_init__(self):site_identity(self.site)

    @property
    def database(self):
        # No underscores or percent: MariaDB database GRANT wildcards do
        # not broaden this site's literal privilege scope.
        return 'vps-'+self.site.slug

    @property
    def user(self):return site_identity(self.site)

    @property
    def account(self):return "'"+self.user+"'@'localhost'"

    def sql(self):
        # No IF NOT EXISTS: a preexisting account/database needs inspection,
        # not silent adoption. The root adapter must journal each DDL step.
        return (
            f"CREATE DATABASE `{self.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;",
            f"CREATE USER {self.account} IDENTIFIED VIA unix_socket WITH MAX_USER_CONNECTIONS 2;",
            f"GRANT {', '.join(PRIVILEGES)} ON `{self.database}`.* TO {self.account};",
        )

    def connection(self):
        return {'driver':'mariadb','socket':MARIADB_SOCKET,'database':self.database,'user':self.user,'authentication':'unix_socket'}

    def config(self):
        # A dedicated reviewed server drop-in (not a patch to vendor config).
        # The adapter must verify effective options and all listeners.
        return ('[mariadbd]\n'
                'skip-networking\n'
                'socket='+MARIADB_SOCKET+'\n'
                'pid-file='+MARIADB_PID+'\n'
                'innodb_buffer_pool_size=64M\n'
                'max_connections=25\n'
                'tmp_table_size=8M\n'
                'max_heap_table_size=8M\n'
                'local_infile=0\n'
                'symbolic-links=0\n')


@dataclass(frozen=True)
class RedisPlan:
    site:SiteSpec

    def __post_init__(self):site_identity(self.site)

    @property
    def name(self):return 'vps-redis-'+self.site.slug

    @property
    def socket(self):return '/run/'+self.name+'/redis.sock'

    def redis_config(self):
        # Memory-only per-site cache. No shared keys, TCP, persistence,
        # modules or external command/config inputs.
        return (f'port 0\nprotected-mode yes\nunixsocket {self.socket}\nunixsocketperm 700\n'
                f'maxmemory {REDIS_CACHE}mb\nmaxmemory-policy allkeys-lru\n'
                'save ""\nappendonly no\ndaemonize no\nsupervised no\n'
                'databases 1\nmaxclients 8\nlogfile ""\n'
                # Root-owned config, run as site's UID. Prevent runtime
                # reconfiguration, module loading and external replication.
                'user default on nopass ~* resetchannels -@all +ping +get +set +del +exists +expire +ttl +pttl +persist +incr +decr +mget +mset\n')

    def service(self):
        return (f'[Unit]\nDescription=Private Redis cache for {self.site.slug}\n'
                '[Service]\nType=exec\n'
                f'User={self.site.user}\nGroup={self.site.user}\n'
                f'RuntimeDirectory={self.name}\nRuntimeDirectoryMode=0700\n'
                f'WorkingDirectory=/run/{self.name}\n'
                f'ExecStart=/usr/bin/redis-server /etc/vps-control-redis/{self.site.slug}.conf\n'
                'Restart=on-failure\nRestartSec=5\n'
                f'MemoryMax={REDIS_MEMORY}M\nCPUQuota=25%\nTasksMax=16\n'
                'UMask=0077\nPrivateTmp=yes\nPrivateDevices=yes\nProtectSystem=strict\n'
                'ProtectHome=yes\nNoNewPrivileges=yes\nCapabilityBoundingSet=\nRestrictAddressFamilies=AF_UNIX\n'
                '[Install]\nWantedBy=multi-user.target\n')


def admission(*,total,available,pressure,hosting_reserved,redis_sites,mariadb_active,requested):
    """Conservative additional-resource check from verified root inventory.

    hosting_reserved is the configured (not RSS) PHP+Python admission ceiling.
    Existing optional limits and OS reserve are accounted even while services
    are idle. A missing or ambiguous inventory is never interpreted as zero.
    """
    if (any(type(x) is not int for x in (total,available,hosting_reserved,redis_sites))
        or total<=0 or not 0<=available<=total or not 0<=hosting_reserved<=total
        or not 0<=redis_sites<=MAX_SITES or type(mariadb_active) is not bool
        or type(pressure) not in (float,int) or not 0<=pressure<=100
        or requested not in ('mariadb','redis')):
        raise ValueError('inventario de capacidade invalido')
    reserve=max(MIN_RESERVE,(total+4)//5)
    already=(MARIADB_MEMORY if mariadb_active else 0)+redis_sites*REDIS_MEMORY
    extra=(0 if mariadb_active else MARIADB_MEMORY) if requested=='mariadb' else REDIS_MEMORY
    # Require both configured limits and currently available physical RAM.
    remaining=min(total-reserve-hosting_reserved-already-extra,available-reserve-extra)
    allowed=(pressure<10 and remaining>=0 and not(requested=='redis' and redis_sites>=MAX_SITES)
             and not(requested=='mariadb' and total<1800))
    return {'allowed':allowed,'reserve_mib':reserve,'existing_optional_mib':already,
            'additional_mib':extra,'margin_mib':remaining}
