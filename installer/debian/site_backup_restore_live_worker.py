"""Fixed root entrypoint only for the exact dedicated transient service."""
import os,pwd,sys
from pathlib import Path
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"))
sys.path.insert(0,str(APP/"agent/src"))
from site_backup_restore_unit import prove_restore
from site_backup_restore_request import consume,contract
from site_backup_restore_runtime import run
from hosting_request_receipt import read_exact
from site_hosting_transaction import require
QUEUE=Path("/var/lib/vps-control-agent-jobs")

def main():
    require(len(sys.argv)==3 and Path(__file__).resolve()==APP/"installer/debian/site_backup_restore_live_worker.py"
            and os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","unidade de restauração obrigatória")
    slug,job=sys.argv[1:]
    def proof():
        prove_restore(slug);return True
    uid=pwd.getpwnam("vps-control-agent").pw_uid
    def reader(job):
        return read_exact(QUEUE/(job+".hosting-request"),uid,lambda value:bool(contract(value)))
    consume(slug,job,reader,run,proof=proof)
    return 0
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,RuntimeError,ValueError):sys.stderr.write("Restauração recusada ou exige revisão.\n");sys.exit(1)
