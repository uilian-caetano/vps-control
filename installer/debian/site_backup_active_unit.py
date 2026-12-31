"""Fixed no-swap transient active PHP backup worker, no site-data write mount.
Only exact managed publication config directories, lock/store and bounded
existing log files required by syntax tests are writable. Certbot directories
are read-only; native locks are held by independently verified hosting parent.
"""
import os,re
from pathlib import Path
from site_specs import SiteSpec
from site_backup_cgroup import ACTIVE_UNIT,prove,stage_identity,plan_policy
from site_backup_restore_unit import PROPERTIES as RESTORE_PROPERTIES
PROPERTIES=tuple("TimeoutStartSec=240" if p.startswith("TimeoutStartSec=") else p for p in RESTORE_PROPERTIES)+("TimeoutStopSec=10","KillMode=control-group")
from site_hosting_transaction import require
NAME=ACTIVE_UNIT.rsplit("/",1)[1]
WORKER="/opt/vps-control-panel/installer/debian/site_backup_active_worker.py"
PATHS=("/etc/nginx/sites-available","/etc/nginx/sites-enabled","/etc/php/8.4/fpm/pool.d",
       "/run/lock","-/var/lib/vps-control-sites/.lock","/var/lib/vps-control-hosting/site-backups",
       "-/var/log/php8.4-fpm.log","-/run/nginx.pid","-/var/log/nginx/access.log","-/var/log/nginx/error.log")
def arguments(slug,job):
    SiteSpec(slug,"backup.example.net")
    require(type(job) is str and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",job),"job ativo inválido")
    return ["/usr/bin/systemd-run","--wait","--collect","--unit="+NAME,
            *["--property="+p for p in (*PROPERTIES,"ReadWritePaths="+" ".join(PATHS))],
            "/usr/bin/python3","-I","-B",WORKER,slug,job]
def mount_proof(raw):
    require(type(raw) is str,"mountinfo inválido")
    rows={};root_rows=[]
    for line in raw.splitlines():
        fields=line.split();require(len(fields)>8 and "-" in fields,"mountinfo inconclusivo")
        point=fields[4];flags=fields[5].split(",")
        if point=="/":root_rows.append(flags)
        require(not (point=="/etc" or point.startswith("/etc/")) or "rw" not in flags or point in PATHS,"mount de configuração não autorizado")
        require(not (point=="/srv" or point.startswith("/srv/")) or "rw" not in flags,"site gravável no backup ativo")
        require(not (point=="/etc/letsencrypt" or point.startswith("/etc/letsencrypt/") or
                     point=="/var/lib/letsencrypt" or point.startswith("/var/lib/letsencrypt/") or
                     point=="/var/log/letsencrypt" or point.startswith("/var/log/letsencrypt/")) or "rw" not in flags,
                "diretório Certbot gravável")
        if point in PATHS:rows.setdefault(point,[]).append(flags)
    require(len(root_rows)==1 and "ro" in root_rows[0],"raiz deve permanecer somente leitura")
    for point in PATHS:
        if not point.startswith("-"):require(len(rows.get(point,[]))==1 and "rw" in rows[point][0],"mount de backup ativo divergente")
    return True
def prove_active_unit():
    require(os.getresuid()==os.getresgid()==(0,0,0),"coordenador exige root")
    status=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(status["NoNewPrivs"].strip()=="1" and all(int(status[k],16)==0xe3 for k in ("CapEff","CapPrm","CapBnd"))
            and all(int(status[k],16)==0 for k in ("CapInh","CapAmb")),"capacidades backup ativo divergentes")
    mount_proof(Path("/proc/self/mountinfo").read_text())
    return plan_policy(prove(ACTIVE_UNIT),ACTIVE_UNIT),stage_identity()
