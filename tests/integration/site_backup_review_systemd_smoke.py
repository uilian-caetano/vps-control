"""Disposable fixed receipt-review unit: real native locks/cgroup/scope.
Only fixture stores and source inventory/health projection are substituted.
"""
import errno,json,os,sys
from pathlib import Path
from unittest.mock import patch
APP=Path("/opt/vps-control-panel");sys.path.insert(0,str(APP/"installer/debian"));sys.path.insert(0,str(APP/"tests"))
import site_backup_active_launcher as launcher
import site_backup_active_request as request
import site_backup_maintenance as base
import release_compatibility
from site_backup_systemd_active_runtime_smoke import fixture_source
from activate_hosting_site import run
from site_hosting_transaction import require
BASE=Path("/var/lib/cdns-active-fixture");STORE=BASE/"store";REQUESTS=STORE/"active-requests"

def main():
    require(os.getenv("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"disposable only")
    require(len(sys.argv) in (5,6) and sys.argv[1]=="--worker" and sys.argv[2] in ("plan","apply"),
            "fixture worker args invalid")
    op,job,domain=sys.argv[2:5];approval=sys.argv[5] if len(sys.argv)==6 else None
    require(domain=="activefixture.example.net" and (op=="plan")== (approval is None),"fixture request invalid")
    source,_,_=fixture_source("activefixture")
    def services():
        for svc in ("nginx.service","php8.4-fpm.service"):run("/usr/bin/systemctl","is-active","--quiet",svc)
        listening=run("/usr/bin/ss","-H","-ltn",capture_output=True,text=True).stdout
        return {"fixture":sorted(set(line.split()[3] for line in listening.splitlines()))}
    folder=STORE/"jobs"/job.replace("-","")
    with patch.multiple(base,STORE=STORE,HISTORY=STORE/"jobs",ARCHIVES=STORE/"archives"),patch.multiple(launcher,
          HISTORY=STORE/"jobs",ARCHIVES=STORE/"archives",source_material=source,private_storage=base.private_storage,
          service_proof=services,receipts=lambda:request.receipts(root=REQUESTS)),patch.object(
          release_compatibility,"compatible_pair",lambda _:{"fixture":"approved disposable pair"}):
        require(launcher.review_scope(job,op=="apply"),"review scope not proved")
        # No site tree is writable. Plan additionally cannot open original
        # receipt for write even under root. No content is changed in tests.
        readonly=[Path("/srv/vps-control/sites/activefixture/public/index.php")]
        if op=="plan":readonly.append(folder/"transaction.json")
        for path in readonly:
            try:fd=os.open(path,os.O_WRONLY|os.O_NOFOLLOW)
            except OSError as exc:require(exc.errno==errno.EROFS,"read-only review path not proved")
            else:os.close(fd);raise RuntimeError("unexpected review write access")
        print(json.dumps(launcher.reconcile_pre_capture(job,domain,approval),ensure_ascii=True),flush=True)
if __name__=="__main__":main()
