"""Root-only startup receipt bound to exact generation and live sshd PID.

Contains no username, credential digest, key or password; only an opaque
generation digest plus process identity. The restricted worker can verify
the receipt and kernel listener without entering the daemon's namespace.
"""
import hashlib,json,os
from pathlib import Path
from site_hosting_transaction import directory,create,require,sync_directory
from site_sftp_store import read_bytes
from site_sftp_alias_startup import read_generation,execution
from site_backup_quiescence import process_start,process_uid

RUNDIR=Path("/run/vps-control-sftp")
NAME="login-generation.json"
BOOT=Path("/proc/sys/kernel/random/boot_id")

def record(generation,owner):
    require(type(owner) is dict and set(owner)=={"boot","pid","start"} and owner==execution(**owner),"identidade de daemon inválida")
    material=json.dumps(read_generation(generation),sort_keys=True,separators=(",",":")).encode("ascii")
    return {"version":1,"generation_sha256":hashlib.sha256(material).hexdigest(),"owner":owner}

def identity(pid):
    proc=Path("/proc")/str(pid)
    require(process_uid(proc)==(0,)*4 and (proc/"cgroup").read_text().strip()=="0::/system.slice/vps-control-sftp.service",
            "identidade do daemon SFTP não comprovada")
    return execution(BOOT.read_text().strip(),pid,process_start(proc))

def publish(generation):
    require(os.geteuid()==0 and generation["isolated"],"recibo de daemon inválido")
    directory(RUNDIR);require(RUNDIR.resolve()==RUNDIR,"runtime SFTP divergente")
    owner=identity(os.getpid());path=RUNDIR/NAME
    value=record(generation,owner)
    create(path,(json.dumps(value,sort_keys=True)+"\n").encode("ascii"),0o600);sync_directory(RUNDIR)
    require(json.loads(read_bytes(path,0o600,4096))==value and identity(os.getpid())==owner,"recibo de login divergente")
    return True

def verify(generation):
    from site_sftp_systemd import verify_service_identity
    require(generation["isolated"] and generation["records"],"geração sem daemon")
    directory(RUNDIR);require(RUNDIR.resolve()==RUNDIR,"runtime SFTP divergente")
    pid=verify_service_identity(alias=True);owner=identity(pid)
    value=json.loads(read_bytes(RUNDIR/NAME,0o600,4096))
    require(value==record(generation,owner) and verify_service_identity(alias=True)==pid and identity(pid)==owner,
            "daemon sem recibo da geração exata")
    return True
