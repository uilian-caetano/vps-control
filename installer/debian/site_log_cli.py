"""Fixed inventory-bound log job; drops to the site's UID before I/O."""
import argparse,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_specs import SiteSpec
from site_publication_inventory import load
from provision_site_account import state_lock,manifest_path,read_manifest,verify
from site_hosting_transaction import require
from site_log_scope import canonical_root,prepare_file,tail,rotate,FILES,replace_projection,RETAIN


def main():
    p=argparse.ArgumentParser()
    p.add_argument("slug");p.add_argument("action",choices=("tail","prepare","rotate","project-python"))
    p.add_argument("name",choices=sorted(FILES));p.add_argument("--confirm",action="store_true")
    args=p.parse_args()
    require(os.geteuid()==0,"inventário exige root")
    SiteSpec(args.slug,"probe.test",local=True)
    require(args.action=="tail" or args.confirm is True,"confirmação obrigatória")
    lock=state_lock()
    try:
        target,state,_=load(args.slug);site=target.site
        require(state in {"reserved","active"},"site não provisionado")
        record=read_manifest(manifest_path(args.slug));verify(site,record)
        if args.action=="project-python":
            require(args.name=="python-error.log" and target.runtime in {"python-wsgi","python-asgi"},"runtime inválido")
            from site_python_runtime import STATE,verify_live
            from site_hosting_tls_transaction import read_record
            verify_live(target,read_record(STATE/(site.slug+".json")))
        uid,gid=record["uid"],record["gid"]
        os.setgroups([]);os.setgid(gid);os.setuid(uid)
        root=canonical_root(site)
        if args.action=="tail":
            try:data=tail(root,uid,gid,args.name,limit=3600)
            except FileNotFoundError:data=b""
            # Bound UTF-8 result even if bytes were invalid. No shell/markup.
            result=data.decode("utf-8","replace").encode("utf-8")[-3600:].decode("utf-8","ignore")
            print(result if result else "Nenhum registro disponível.")
        elif args.action=="project-python":
            replace_projection(root,uid,gid,args.name,sys.stdin.buffer.read(RETAIN+1));print("Diagnóstico projetado.")
        elif args.action=="prepare":
            prepare_file(root,uid,gid,args.name);print("Pasta privada e arquivo preparados.")
        else:
            try:result=rotate(root,uid,gid,args.name)
            except FileNotFoundError:result="missing"
            print(result)
    finally:os.close(lock)
if __name__=="__main__":
    try:main()
    except (OSError,RuntimeError,ValueError,KeyError):raise SystemExit("FALHA: diagnóstico de site recusado") from None
