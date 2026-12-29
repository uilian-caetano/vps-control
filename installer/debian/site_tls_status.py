"""Publish minimal verified TLS metadata to the unprivileged agent.

Root writes only after certificate, vhost and live HTTPS/PHP are verified.
The agent may read it; the panel user cannot alter the file. This is a
timestamped verification, not a continuous availability assertion.
"""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time
from site_specs import SiteSpec,domain_name
from site_hosting_transaction import require,sync_directory

BASE=Path("/var/lib/vps-control-hosting-worker")
STATE=BASE/"tls-status"


def record(candidate,cert,*,now=None):
    slug=candidate["slug"]
    names=candidate["domains"]
    require(isinstance(names,list) and 1<=len(names)<=10 and len(names)==len(set(names)),
            "nomes TLS invalidos")
    SiteSpec(slug,names[0]);names=[domain_name(v,local=False) for v in names]
    checked=int(time.time() if now is None else now)
    output=subprocess.run(["/usr/bin/openssl","x509","-in",str(cert),"-noout","-enddate"],
                          check=True,capture_output=True,text=True,timeout=10,
                          env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C"}).stdout.strip()
    require(output.startswith("notAfter="),"validade de certificado ausente")
    expiry=int(datetime.strptime(output[9:],"%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc).timestamp())
    require(expiry>checked,"certificado expirado")
    return {"slug":slug,"domains":names,"checked_at":checked,"expires_at":expiry}


def publish(candidate,cert):
    import pwd
    require(os.geteuid()==0,"requer root")
    group=pwd.getpwnam("vps-control-agent").pw_gid
    info=BASE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==group
            and stat.S_IMODE(info.st_mode)==0o750,"diretorio do worker inseguro")
    try:STATE.mkdir(mode=0o750)
    except FileExistsError:pass
    else:os.chown(STATE,0,group);STATE.chmod(0o750)
    info=STATE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==group
            and stat.S_IMODE(info.st_mode)==0o750,"diretorio de status inseguro")
    value=record(candidate,cert);target=STATE/(value["slug"]+".json")
    if os.path.lexists(target):
        info=target.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_gid==group
                and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o640,"status TLS existente inseguro")
    data=(json.dumps(value,sort_keys=True)+"\n").encode("ascii")
    with tempfile.NamedTemporaryFile(dir=STATE,prefix=".tls-status-",delete=False) as out:
        temp=Path(out.name)
        try:
            os.fchown(out.fileno(),0,group);os.fchmod(out.fileno(),0o640)
            out.write(data);out.flush();os.fsync(out.fileno())
        except BaseException:
            temp.unlink(missing_ok=True);raise
    try:os.replace(temp,target);sync_directory(STATE)
    finally:temp.unlink(missing_ok=True)
