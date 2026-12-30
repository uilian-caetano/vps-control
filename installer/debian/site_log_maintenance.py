"""Small bounded rotation pass for proved PHP sites. No root log access."""
import fcntl,os,stat,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_hosting_transaction import require,directory
from provision_site_account import STATE,read_manifest
from site_publication_inventory import load
from activate_hosting_site import LOCK
from site_backup_active_request import require_clear

def main():
    require(os.geteuid()==0,"manutenção exige root")
    if not STATE.exists():return
    directory(STATE,private=True)
    descriptor=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(descriptor)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        try:fcntl.flock(descriptor,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        try:require_clear()
        except RuntimeError:return
        manifests=sorted(STATE.glob("*.json"))
        require(len(manifests)<=1024,"inventário de logs extenso")
        live=[]
        for manifest in manifests:
            try:
                row=read_manifest(manifest)
                if row["status"]=="active":live.append((row["slug"],row["uid"]))
            except (OSError,RuntimeError,ValueError):print("manifesto de diagnóstico recusado",flush=True)
        batch=8 # At most 8 × (6s journal + 4s delegated writer), below 120s.
        pages=max(1,(len(live)+batch-1)//batch);offset=(int(time.time())//600%pages)*batch
        for slug,uid in live[offset:offset+batch]:
            try:
                target,state,_=load(slug)
                if state not in {"reserved","active"}:continue
                # Only the delegated site-UID process accesses diagnostic files.
                # PHP missing log scopes are not created during retention.
                args=["/usr/bin/python3","-I","-B",str(Path(__file__).resolve().parent/"site_log_cli.py"),target.site.slug]
                if target.runtime=="php":
                    args.extend(["rotate","php-error.log","--confirm"])
                    input_opts={"stdin":subprocess.DEVNULL}
                elif target.runtime in {"python-wsgi","python-asgi"}:
                    from site_python_log_projection import collect
                    data=collect(target,uid)
                    args.extend(["project-python","python-error.log","--confirm"])
                    input_opts={"input":data}
                else:continue
                proc=subprocess.run(args,**input_opts,stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,timeout=4,check=False)
                if proc.returncode:print("diagnóstico do site requer revisão",flush=True)
            except (OSError,RuntimeError,ValueError,KeyError,subprocess.SubprocessError):
                print("diagnóstico do site requer revisão",flush=True)
    finally:os.close(descriptor)

if __name__=="__main__":main()
