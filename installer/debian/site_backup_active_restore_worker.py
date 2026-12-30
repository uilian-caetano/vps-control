"""Fixed installed entry for the scoped active PHP restore child."""
import os,pwd,sys
from pathlib import Path
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
from site_backup_active_restore_unit import prove_active_restore_unit
from site_backup_active_request import consume
from site_backup_active_restore_runtime import contract,run
from hosting_request_receipt import read_exact
from site_hosting_transaction import require
QUEUE=Path("/var/lib/vps-control-agent-jobs")

def main():
    require(len(sys.argv)==3 and Path(__file__).resolve()==APP/"installer/debian/site_backup_active_restore_worker.py"
            and os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","unidade de restauração ativa obrigatória")
    slug,job=sys.argv[1:]
    def unit_proof():prove_active_restore_unit(slug);return True
    uid=pwd.getpwnam("vps-control-agent").pw_uid
    def reader(job):return read_exact(QUEUE/(job+".hosting-request"),uid,lambda p:bool(contract(p)))
    consume(slug,job,reader,run,unit_proof=unit_proof);return 0
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,RuntimeError,ValueError):sys.stderr.write("Restauração ativa recusada ou exige revisão.\n");sys.exit(1)
