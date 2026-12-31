"""Read-only inventory of the CDNS-managed web firewall, never other rules.

A dedicated root oneshot owns only its status projection. No user input,
commands beyond nft list tables, foreign rule reads, policy writes or adoption.
"""
import json,os,stat,subprocess,tempfile,time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_firewall_inventory import listing,ENV
from site_hosting_transaction import require,sync_directory

STATE=Path("/var/lib/vps-control-firewall-status")
MARKER=Path("/var/lib/vps-control-hosting/firewall/ownership.json")
STATES={"not-configured","review","unavailable"}

def inspect(*,runner=subprocess.run,marker=MARKER,now=None):
    now=int(time.time()) if now is None else now
    require(type(now) is int and now>0,"horário de firewall inconclusivo")
    try:
        raw=runner(["/usr/sbin/nft","-j","-n","list","tables"],check=True,capture_output=True,text=True,timeout=5,env=ENV).stdout
        present=listing(raw)
        # Any pre-existing table or marker requires review until the dedicated
        # transaction adapter can prove ownership. Never query foreign rules.
        status="review" if present or os.path.lexists(marker) else "not-configured"
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
        status="unavailable"
    return {"status":status,"checked_at":now}

def validate(value):
    require(type(value) is dict and set(value)=={"status","checked_at"} and value["status"] in STATES
            and type(value["checked_at"]) is int and value["checked_at"]>0,"projeção firewall inválida")
    return value

def publish(value,*,state=STATE):
    value=validate(value);state=Path(state);info=state.lstat()
    require(state.resolve()==state and stat.S_ISDIR(info.st_mode) and info.st_uid==0
            and info.st_gid==os.getegid() and stat.S_IMODE(info.st_mode)==0o750,"estado firewall inseguro")
    target=state/"status.json"
    if os.path.lexists(target):
        fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        try:
            old=os.fstat(fd)
            require(stat.S_ISREG(old.st_mode) and old.st_uid==0 and old.st_gid==os.getegid()
                    and old.st_nlink==1 and stat.S_IMODE(old.st_mode)==0o640 and 0<old.st_size<=256,"status firewall inseguro")
            validate(json.loads(os.read(fd,257)))
        finally:os.close(fd)
    # State directory is root-owned and not group writable. Only this unit
    # writes the exact validated name; unexpected old files are not replaced.
    with tempfile.NamedTemporaryFile(dir=state,prefix=".status-",delete=False) as out:
        temp=Path(out.name)
        try:
            os.fchmod(out.fileno(),0o640);out.write((json.dumps(value,separators=(",",":"))+"\n").encode("ascii"));out.flush();os.fsync(out.fileno())
        except BaseException:temp.unlink(missing_ok=True);raise
    try:
        os.replace(temp,target);sync_directory(state)
    finally:temp.unlink(missing_ok=True)

def main():
    require(os.geteuid()==0 and len(sys.argv)==1,"diagnóstico firewall exige worker root fixo")
    publish(inspect())
if __name__=="__main__":main()
