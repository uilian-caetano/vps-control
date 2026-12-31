"""Installed fixed entrypoint for active-site backup transient unit."""
import os,pwd,sys
from pathlib import Path
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"agent/src"))
from site_backup_active_unit import prove_active_unit
from site_backup_active_request import consume,contract
from site_backup_active_runtime import run
from hosting_request_receipt import read_exact
from site_hosting_transaction import require
QUEUE=Path("/var/lib/vps-control-agent-jobs")
def main():
    require(len(sys.argv)==3 and Path(__file__).resolve()==APP/"installer/debian/site_backup_active_worker.py"
            and os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","unidade de backup ativo obrigatória")
    slug,job=sys.argv[1:]
    def unit_proof():prove_active_unit();return True
    uid=pwd.getpwnam("vps-control-agent").pw_uid
    def reader(job):return read_exact(QUEUE/(job+".hosting-request"),uid,lambda p:bool(contract(p)))
    consume(slug,job,reader,run,unit_proof=unit_proof);return 0
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,RuntimeError,ValueError):sys.stderr.write("Backup ativo recusado ou exige revisão.\n");sys.exit(1)
