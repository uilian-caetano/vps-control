"""Disposable actual Certbot-lock parent for active scope exchange fixture."""
import json,os,subprocess,sys,time,urllib.request,urllib.error,uuid
from pathlib import Path
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"))
from site_backup_active_locks import collect,prove
from site_backup_active_restore_unit import arguments
from site_removal_renewal import certbot_locks
from site_hosting_transaction import require,create
BASE=Path("/var/lib/cdns-active-fixture")
def main():
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and Path("/.dockerenv").exists()
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"},"somente fixture descartável")
    with certbot_locks():
        native=collect();create(BASE/"restore-scope-native.json",(json.dumps(native,sort_keys=True)+"\n").encode(),0o600)
        args=arguments("activefixture",str(uuid.uuid4()))
        args=[arg.replace("/var/lib/vps-control-hosting/site-backups",str(BASE)) if arg.startswith("--property=ReadWritePaths=") else arg for arg in args]
        args[-3:]=[str(APP/"tests/site_backup_active_restore_scope_smoke.py")]
        args.insert(1,"--setenv=VPS_CONTROL_CI_DISPOSABLE=1")
        p=subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=265,check=False)
        require(p.returncode==0 and prove(native),"restauração ativa sintética recusada")
    request=urllib.request.Request("http://127.0.0.1/",headers={"Host":"activefixture.example.net"})
    deadline=time.monotonic()+15
    while True:
        try:
            with urllib.request.urlopen(request,timeout=3) as r:
                require(r.status==200 and r.read(128)==b"restored fixture","resposta restaurada divergente")
            break
        except urllib.error.HTTPError as e:
            require(e.code==503 and e.headers.get("X-CDNS-Maintenance")=="activefixture" and time.monotonic()<deadline,
                    "site não retomado após restauração")
            time.sleep(.25)
    print("OK parent observed restored PHP after real scoped exchange, no external network.",flush=True)
if __name__=="__main__":main()
