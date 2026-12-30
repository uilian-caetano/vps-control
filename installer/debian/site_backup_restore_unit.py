"""Fixed transient restore process confinement and per-site mount proof.

No caller command or path. A future root dispatcher must prove approved
request identity, site inactivity, exact prior marker, root receipt and
global lock. Production launch remains unconnected.
"""
from pathlib import Path
from site_specs import SiteSpec
from site_backup_cgroup import RESTORE_UNIT,prove,stage_identity,plan_policy
from site_hosting_transaction import require
NAME=RESTORE_UNIT.rsplit("/",1)[1]
WORKER="/opt/vps-control-panel/installer/debian/site_backup_restore_live_worker.py"
PROPERTIES=(
    "Type=oneshot","TimeoutStartSec=180","UMask=0077","NoNewPrivileges=yes","PrivateTmp=yes","PrivateDevices=yes",
    "ProtectHome=yes","ProtectSystem=strict","ProtectControlGroups=yes","ProtectKernelTunables=yes","ProtectKernelModules=yes",
    "RestrictNamespaces=yes","RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK",
    "IPAddressDeny=any","IPAddressAllow=localhost",
    "TemporaryFileSystem=/run/vps-control-site-backup:rw,nosuid,nodev,noexec,noswap,mode=0711,size=64M",
    "MemoryMax=256M","MemorySwapMax=0","MemoryZSwapMax=0","TasksMax=8",
    "CapabilityBoundingSet=CAP_CHOWN CAP_SETUID CAP_SETGID CAP_DAC_OVERRIDE CAP_KILL",
)
def site_path(slug):
    return Path(SiteSpec(slug,"restore.example.net").root).parent

def arguments(slug,job):
    import re
    require(type(job) is str and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",job),"job inválido")
    paths=(str(site_path(slug)),"/run/lock","-/var/lib/vps-control-sites/.lock","/var/lib/vps-control-hosting/site-backups")
    return ["/usr/bin/systemd-run","--wait","--collect","--unit="+NAME,
            *["--property="+p for p in (*PROPERTIES,"ReadWritePaths="+" ".join(paths))],
            "/usr/bin/python3","-I","-B",WORKER,slug,job]

def mount_scope(raw,slug):
    wanted=str(site_path(slug));rows=[]
    for line in raw.splitlines():
        fields=line.split();require(len(fields)>8 and "-" in fields,"mountinfo inconclusivo")
        path=fields[4]
        if path==wanted:rows.append(fields[5].split(","))
        require(not path.startswith(wanted+"/"),"mount aninhado no site exige revisão")
    require(len(rows)==1 and "rw" in rows[0],"site não possui mount gravável exato")
    return True

def prove_restore(slug):
    import os
    require(os.getresuid()==os.getresgid()==(0,0,0),"coordenador restore exige root")
    status=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(status["NoNewPrivs"].strip()=="1" and all(int(status[k],16)==0xe3 for k in ("CapEff","CapPrm","CapBnd"))
            and all(int(status[k],16)==0 for k in ("CapInh","CapAmb")),"capacidades restore divergentes")
    mount_scope(Path("/proc/self/mountinfo").read_text(),slug)
    return plan_policy(prove(RESTORE_UNIT),RESTORE_UNIT),stage_identity()
