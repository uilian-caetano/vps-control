"""Start exact transient worker after protected queue read; no shell fallback."""
import subprocess
from pathlib import Path
from site_backup_restore_request import prepare,collect,contract
from site_backup_restore_unit import arguments
from site_hosting_transaction import require
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8","HOME":"/nonexistent"}

def launch(params,job,receipt,*,runner=subprocess.run):
    contract(params)
    path,row=prepare(params,job,receipt)
    try:
        result=runner(arguments(params["slug"],job),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,timeout=190,env=ENV,check=False)
    except subprocess.SubprocessError as exc:
        raise RuntimeError("unidade de restauração inconclusiva") from exc
    require(result.returncode==0,"unidade de restauração recusou operação")
    return collect(path,row)
