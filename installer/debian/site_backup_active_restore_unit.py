"""Fixed no-swap transient active PHP restore worker scope.

Extends approved active backup publication directory mounts by a single
validated site's data root. All other site trees remain read-only. No
caller-selected command, device, cgroup, path or capability expansion.
"""
import os,re
from pathlib import Path
from site_backup_cgroup import ACTIVE_RESTORE_UNIT,prove,stage_identity,plan_policy
from site_backup_active_unit import PROPERTIES as ACTIVE_PROPERTIES,PATHS
PROPERTIES=tuple("TimeoutStartSec=300" if p.startswith("TimeoutStartSec=") else p for p in ACTIVE_PROPERTIES)
from site_backup_restore_unit import site_path
from site_hosting_transaction import require

NAME=ACTIVE_RESTORE_UNIT.rsplit("/",1)[1]
WORKER="/opt/vps-control-panel/installer/debian/site_backup_active_restore_worker.py"

def arguments(slug,job):
    selected=str(site_path(slug))
    require(type(job) is str and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",job),"job de restauração ativa inválido")
    paths=(*PATHS,selected)
    return ["/usr/bin/systemd-run","--wait","--collect","--unit="+NAME,
            *["--property="+p for p in (*PROPERTIES,"ReadWritePaths="+" ".join(paths))],
            "/usr/bin/python3","-I","-B",WORKER,slug,job]

def mount_proof(raw,slug):
    selected=str(site_path(slug));paths=(*PATHS,selected)
    require(type(raw) is str,"mountinfo inválido")
    rows={};roots=[]
    for line in raw.splitlines():
        fields=line.split();require(len(fields)>8 and "-" in fields,"mountinfo inconclusivo")
        point=fields[4];flags=fields[5].split(",")
        if point=="/":roots.append(flags)
        require(not (point=="/etc" or point.startswith("/etc/")) or "rw" not in flags or point in PATHS,
                "mount de configuração não autorizado")
        require(not (point=="/srv" or point.startswith("/srv/")) or "rw" not in flags or point==selected,
                "outro site possui escrita")
        require(not point.startswith(selected+"/"),"mount aninhado no site exige revisão")
        require(not any(point==p or point.startswith(p+"/") for p in ("/etc/letsencrypt","/var/lib/letsencrypt","/var/log/letsencrypt"))
                or "rw" not in flags,"diretório Certbot gravável")
        if point in paths:rows.setdefault(point,[]).append(flags)
    require(len(roots)==1 and "ro" in roots[0],"raiz deve permanecer somente leitura")
    for point in paths:
        if not point.startswith("-"):require(len(rows.get(point,[]))==1 and "rw" in rows[point][0],"mount de restauração ativa divergente")
    return True

def prove_active_restore_unit(slug):
    require(os.getresuid()==os.getresgid()==(0,0,0),"coordenador exige root")
    status=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(status["NoNewPrivs"].strip()=="1" and all(int(status[k],16)==0xe3 for k in ("CapEff","CapPrm","CapBnd"))
            and all(int(status[k],16)==0 for k in ("CapInh","CapAmb")),"capacidades de restauração ativa divergentes")
    mount_proof(Path("/proc/self/mountinfo").read_text(),slug)
    return plan_policy(prove(ACTIVE_RESTORE_UNIT),ACTIVE_RESTORE_UNIT),stage_identity()
