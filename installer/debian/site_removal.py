"""Conservative removal transaction for exact managed sites.

Public resources are deactivated only after independent proofs of ownership.
No permanent file or certificate deletion is performed here.
"""
import argparse
from contextlib import closing,ExitStack
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_publication_inventory import snapshot,load
from site_publication_journal import PublicationJournal,JOB
from site_hosting_transaction import require,directory,journal
from site_removal_quarantine import quarantine

FP=re.compile(r"[0-9a-f]{64}\Z")
REASONS={"inventory","sftp","account","checkpoint","http","renewal","dns","deactivate","quarantine","commit"}


def fresh_removal_boundary(history,slug):
    """A preflight refusal never creates a removal diary or backup.

    Retry from the beginning only when both are absent. The caller still
    independently revalidates inventory, account, runtime, renewal and DNS.
    """
    directory(history,private=True)
    require(not os.path.lexists(history/(slug+".json"))
            and not any(history.glob(slug+".*")),"historico de remocao anterior exige revisao")
    return True


def inventory_delete(db,slug,fingerprint,expected_state):
    """Caller holds a write transaction. Delete only the exact identity and aliases."""
    target,state,_=snapshot(db,slug)
    require(target.fingerprint==fingerprint and state==expected_state and state in {"draft","reserved","active"},"inventario alterado")
    require(db.execute("PRAGMA foreign_keys").fetchone()[0]==1,"chaves estrangeiras obrigatorias")
    cursor=db.execute("DELETE FROM sites WHERE id=? AND slug=? AND primary_domain=? AND state=? AND created_at=?",
                      (target.id,slug,target.site.domain,state,target.created_at))
    require(cursor.rowcount==1 and db.execute("SELECT count(*) FROM site_domains WHERE site_id=?",(target.id,)).fetchone()[0]==0,
            "exclusao do inventario nao confirmada")
    return target


def commit_inventory(slug,fingerprint,state):
    import pwd
    import bind_site_inventory as inventory
    require(os.geteuid()==pwd.getpwnam(inventory.PANEL).pw_uid,"conta do painel obrigatoria")
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            inventory_delete(db,slug,fingerprint,state)
            require(db.execute("PRAGMA foreign_key_check").fetchone() is None,"integridade divergente")


def require_no_runtime(target):
    site=target.site;slug=site.slug
    paths=["/etc/nginx/sites-available/vps-site-"+slug+".conf","/etc/nginx/sites-enabled/vps-site-"+slug+".conf",
           "/etc/php/8.4/fpm/pool.d/vps-site-"+slug+".conf",site.socket,"/etc/letsencrypt/live/vps-control-"+slug,
           "/etc/letsencrypt/archive/vps-control-"+slug,"/etc/letsencrypt/renewal/vps-control-"+slug+".conf",
           "/etc/systemd/system/vps-python-"+slug+".service","/etc/systemd/system/vps-python-"+slug+".socket",
           "/run/vps-python-"+slug+".sock","/etc/vps-control-sites/python/"+slug+".env",
           "/var/lib/vps-control-hosting/dns-owned/"+slug+".json","/var/lib/vps-control-hosting/"+slug+".json",
           "/var/lib/vps-control-hosting/tls-"+slug+".json",
           "/var/lib/vps-control-hosting/python-runtime/"+slug+".json","/var/lib/vps-control-hosting/python-preparation/"+slug+".json"]
    require(all(not os.path.lexists(path) for path in paths),"recursos ativos requerem desativacao verificada")


def require_idle_uid(uid,*,proc=Path("/proc")):
    require(type(uid) is int and uid>0,"UID invalido")
    for entry in proc.iterdir():
        if not entry.name.isdigit():continue
        try:lines=(entry/"status").read_text().splitlines()
        except (FileNotFoundError,ProcessLookupError):continue
        values=[line.split()[1:] for line in lines if line.startswith("Uid:")]
        require(len(values)==1 and len(values[0])==4,"UID de processo inconclusivo")
        require(uid not in [int(v) for v in values[0]],"processo ativo do site; desativacao obrigatoria")


def optional_runtime_absent(target):
    from site_sftp_identity import require_revoked
    require_revoked(target.site)
    slug=target.site.slug
    paths=["/etc/systemd/system/vps-python-"+slug+".service","/etc/systemd/system/vps-python-"+slug+".socket",
           "/run/vps-python-"+slug+".sock","/etc/vps-control-sites/python/"+slug+".env",
           "/var/lib/vps-control-python/"+slug+".json","/var/lib/vps-control-hosting/python-runtime/"+slug+".json",
           "/var/lib/vps-control-hosting/python-preparation/"+slug+".json","/var/lib/vps-control-sftp/"+slug,
           "/var/lib/vps-control-sftp/"+slug+".json"]
    require(all(not os.path.lexists(path) for path in paths),"runtime opcional exige adaptador de remocao")


def publication_removable(pub,state,local,*,python=False):
    if pub is None:return True
    if local:return state=="reserved" and (pub["status"]=="done" or (python and pub["status"]=="failed" and pub["stage"]=="runtime"))
    if state=="active":return pub["status"]=="done" or (pub["status"]=="failed" and pub["stage"]=="ssl")
    return pub["status"]=="failed" and pub["stage"] in ({"reserve","dns","http","runtime"} if python else {"reserve","dns","http"})


def absent_public_http(target):
    slug=target.site.slug
    paths=["/etc/nginx/sites-available/vps-site-"+slug+".conf","/etc/nginx/sites-enabled/vps-site-"+slug+".conf",
           "/etc/php/8.4/fpm/pool.d/vps-site-"+slug+".conf",target.site.socket,
           "/var/lib/vps-control-hosting/"+slug+".json","/var/lib/vps-control-hosting/tls-"+slug+".json",
           "/var/lib/vps-control-hosting/tls-"+slug+"-http.conf"]
    require(all(not os.path.lexists(path) for path in paths),"HTTP/TLS requer revisao")


def absent_certificate(slug):
    name="vps-control-"+slug
    require(all(not os.path.lexists(path) for path in ("/etc/letsencrypt/live/"+name,"/etc/letsencrypt/archive/"+name,
            "/etc/letsencrypt/renewal/"+name+".conf")),"certificado sem diario gerenciado")


def wait_idle(uid,*,timeout=20):
    deadline=time.monotonic()+timeout
    while True:
        try:require_idle_uid(uid);return
        except RuntimeError as error:
            if str(error)!="processo ativo do site; desativacao obrigatoria" or time.monotonic()>=deadline:raise
            time.sleep(0.5)


def remove_local(slug,fingerprint,job):
    return remove_site(slug,fingerprint,job,public=False)


def resumable_checkpoint(value,target,new_job):
    """Only the legacy failure before renewal source mutation is resumable."""
    require(isinstance(value,dict) and set(value)=={"slug","domain","fingerprint","job","status","quarantine","runtime","renewal","dns"}
            and value["slug"]==target.site.slug and value["domain"]==target.site.domain and value["fingerprint"]==target.fingerprint
            and isinstance(value["job"],str) and JOB.fullmatch(value["job"]) and value["job"]!=new_job
            and value["status"]=="review" and value["quarantine"] is None and value["runtime"]=="disabled"
            and value["renewal"]=="none" and value["dns"]=="preserved","remocao nao possui limite seguro de retomada")
    return value["job"]


def restartable_checkpoint(value,target,new_job):
    """A failed, independently restored HTTP deactivation may start over.

    The checkpoint itself is not enough: canonical current configuration,
    exact private backups and an untouched renewal/DNS boundary are proved
    separately before a fresh attempt is journaled.
    """
    required={"slug","domain","fingerprint","job","status","quarantine","runtime","renewal","dns"}
    require(isinstance(value,dict) and set(value) in (required,required|{"resumed_from"})
            and value["slug"]==target.site.slug and value["domain"]==target.site.domain and value["fingerprint"]==target.fingerprint
            and isinstance(value["job"],str) and JOB.fullmatch(value["job"]) and value["job"]!=new_job
            and value["status"]=="review" and value["quarantine"] is None and value["runtime"]=="none"
            and value["renewal"]=="none" and value["dns"]=="preserved","remocao anterior nao foi restaurada")
    if "resumed_from" in value:
        require(isinstance(value["resumed_from"],str) and JOB.fullmatch(value["resumed_from"])
                and value["resumed_from"]!=value["job"],"historico de retomada divergente")
    return value["job"]


def restored_http_boundary(runtime,backup,previous=None):
    """No backup or exact pre-mutation/rolled-back evidence is required."""
    from site_hosting_tls_transaction import read_record,check_private_backup
    from site_hosting_transaction import digest
    backup=Path(backup)
    if not os.path.lexists(backup):return True
    directory(backup,private=True)
    require({p.name for p in backup.iterdir()}<={"http","removal.review.json"},"backup anterior exige revisao")
    archived=backup/"removal.review.json"
    if os.path.lexists(archived):
        require(previous is not None and read_record(archived)==previous,"historico de retomada divergente")
    folder=backup/"http"
    if not os.path.lexists(folder):return True
    directory(folder,private=True)
    expected={("nginx.conf" if path==runtime["nginx"] else "fpm.conf"):body for path,body in runtime["files"].items()}
    require({p.name for p in folder.iterdir()}<=set(expected)|{"deactivation.json"},"backup HTTP divergente")
    marker=folder/"deactivation.json"
    if os.path.lexists(marker):
        require(read_record(marker)=={"slug":runtime["slug"],"status":"rolled_back",
                "files":{str(path):digest(body) for path,body in runtime["files"].items()},"link":str(runtime["link"])},
                "desativacao anterior nao comprovou rollback")
        require(all(os.path.lexists(folder/name) for name in expected),"backup HTTP incompleto")
    for name,body in expected.items():
        if os.path.lexists(folder/name):check_private_backup(folder/name,body)
    return True


def remove_site(slug,fingerprint,job,*,public=True,expected_domain=None,resume=False,diagnostic=None):
    import fcntl,grp
    import activate_hosting_site as hosting
    import bind_site_inventory as inventory
    from provision_site_account import read_manifest,manifest_path,verify,state_lock,write_manifest,identity
    def phase(name):
        if diagnostic is not None:diagnostic["reason"]=name
    phase("inventory")
    require(os.geteuid()==0 and isinstance(fingerprint,str) and FP.fullmatch(fingerprint) and isinstance(job,str) and JOB.fullmatch(job),"requisicao invalida")
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd);require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        account_fd=state_lock()
        try:
            target,state,occupied=load(slug);site=target.site
            python=target.runtime!="php"
            require(target.fingerprint==fingerprint and (public or site.local) and (not site.local or state in {"draft","reserved"}),"identidade ou estado divergente")
            require(expected_domain is None or expected_domain==site.domain,"dominio principal nao confirmado")
            pub=PublicationJournal(target).read()
            require(publication_removable(pub,state,site.local,python=python),"publicacao pendente ou incerta")
            # Optional database records are checked before any HTTP, TLS,
            # DNS, files or account mutation. Never discard a tenant cache implicitly.
            from site_optional_database_inventory import require_unassigned
            from site_optional_database_host_inventory import guard_site_removal
            phase("inventory");guard_site_removal(slug);require_unassigned(slug)
            phase("sftp")
            if python:
                from site_sftp_identity import require_revoked
                require_revoked(site)
            else:optional_runtime_absent(target)
            phase("account")
            record_path=manifest_path(slug);record=None;gid=grp.getgrnam("www-data").gr_gid
            if state in {"reserved","active"}:
                record=read_manifest(record_path);verify(site,record)
                from site_removal_quarantine import expected_directory,no_nested_mounts
                source=Path(site.root).parent;expected_directory(source,record["uid"],gid);expected_directory(Path(site.root),record["uid"],gid)
                no_nested_mounts(source,Path("/proc/self/mountinfo").read_text(encoding="utf-8"))
                if state!="active" and not python:require_idle_uid(record["uid"])
            else:
                require(not os.path.lexists(record_path) and not os.path.lexists(Path(site.root).parent),"rascunho possui recursos; revisar")
            phase("http")
            python_runtime=None
            if python:
                from site_python_removal import runtime_plan,public_resources,retire_runtime
                from activate_python_http import syntax as python_syntax,reload_nginx as python_reload
                python_runtime=runtime_plan(target,state,record)
            phase("checkpoint")
            history=hosting.STATE/"removal";history.mkdir(mode=0o700,exist_ok=True);directory(history,private=True)
            path=history/(slug+".json");previous=None;backup=None;restart=False
            if resume and not os.path.lexists(path):
                require(public and expected_domain==site.domain,"retomada exige confirmacao do dominio")
                # No journal or backup means the previous attempt failed
                # before it could mutate anything. Re-run all preflight.
                fresh_removal_boundary(history,slug);resume=False
            if resume:
                from site_hosting_tls_transaction import read_record
                require(not python and public and not site.local and state=="active" and expected_domain==site.domain,
                        "retomada de mutacao anterior requer revisao do site ativo")
                previous=read_record(path)
                if previous.get("runtime")=="none":
                    prior_job=restartable_checkpoint(previous,target,job);restart=True
                    backup=history/(slug+"."+prior_job)
                else:
                    prior_job=resumable_checkpoint(previous,target,job)
                    backup=history/(slug+"."+prior_job);directory(backup,private=True)
            else:fresh_removal_boundary(history,slug)
            with ExitStack() as locks:
                phase("http")
                runtime=None;dns=None;ips=None;renewal_review=None
                if site.local:
                    if python:
                        absent_public_http(target);absent_certificate(slug)
                        require(not os.path.lexists(hosting.STATE/"dns-owned"/(slug+".json")),"DNS publico em site local")
                    else:require_no_runtime(target)
                else:
                    from site_removal_public import resources,deactivate
                    from site_removal_renewal import certbot_locks,verify_renewal,disable_renewal,verified_renewal_retry_boundary
                    from site_removal_dns import prepare,apply
                    ips=hosting.read_ips()
                    if state=="active":
                        hosting.services()
                        if python:
                            python_syntax();runtime=public_resources(target,ips,occupied)
                        else:
                            hosting.syntax();runtime=resources(target,ips,occupied,disabled_backup=backup/"http" if resume and not restart else None)
                            if restart:restored_http_boundary(runtime,backup,previous)
                        if runtime["tls"] is not None:
                            phase("renewal")
                            locks.enter_context(certbot_locks())
                            from activate_hosting_tls import lineage
                            lineage(runtime["tls"]);verify_renewal(runtime["tls"])
                            if resume and not restart:renewal_review=verified_renewal_retry_boundary(runtime["tls"],backup);wait_idle(record["uid"])
                        else:
                            require(not resume or restart,"retomada sem TLS")
                            absent_certificate(slug)
                    else:
                        if python:public_resources(target,ips,occupied,active=False)
                        else:absent_public_http(target)
                        absent_certificate(slug)
                    phase("dns")
                    dns=prepare(target,ips)
                phase("inventory")
                require(load(slug)==(target,state,occupied),"inventario mudou antes de remover")
                checkpoint={"slug":slug,"domain":site.domain,"fingerprint":fingerprint,"job":job,"status":"preparing","quarantine":None,
                            "runtime":"none","renewal":"none","dns":"preserved"}
                if resume:
                    if restart:
                        if not os.path.lexists(backup):backup.mkdir(mode=0o700)
                        directory(backup,private=True)
                        archived=backup/"removal.review.json"
                        if os.path.lexists(archived):
                            require(read_record(archived)==previous,"historico de retomada divergente")
                        else:journal(archived,previous,initial=True)
                        checkpoint.update(resumed_from=previous["job"])
                    else:
                        require(renewal_review is not None,"limite de retomada inconclusivo")
                        checkpoint.update(runtime="disabled",resumed_from=previous["job"])
                phase("checkpoint");journal(path,checkpoint,initial=not resume)
                try:
                    if runtime is not None:
                        phase("deactivate")
                        if resume and not restart:
                            original,archived,copy_pair=renewal_review
                            if original is not None:
                                require(not os.path.lexists(archived),"historico de renovacao ocupado")
                                os.rename(original,archived)
                            if copy_pair is not None:
                                require(not os.path.lexists(copy_pair[1]),"historico de copia ocupado")
                                os.rename(*copy_pair)
                            from site_hosting_transaction import sync_directory
                            sync_directory(backup)
                        else:
                            backup=history/(slug+"."+job);backup.mkdir(mode=0o700);directory(backup,private=True)
                            # Keep certificate and renewal data until HTTP/FPM teardown proves safe.
                            if python:
                                deactivate(runtime,backup/"http",syntax=python_syntax,reload_services=python_reload,
                                           require_idle=lambda:None)
                                checkpoint["runtime"]="web-disabled";journal(path,checkpoint)
                            else:
                                deactivate(runtime,backup/"http",syntax=hosting.syntax,reload_services=hosting.reload_services,
                                           require_idle=lambda:wait_idle(record["uid"]))
                                checkpoint["runtime"]="disabled";journal(path,checkpoint)
                        if python:
                            retire_runtime(python_runtime,backup/"python")
                            wait_idle(record["uid"])
                            checkpoint["runtime"]="disabled";journal(path,checkpoint)
                        if runtime["tls"] is not None:
                            phase("renewal")
                            disable_renewal(runtime["tls"],backup)
                            checkpoint["renewal"]="disabled";journal(path,checkpoint)
                    if python and runtime is None and python_runtime["files"]:
                        phase("deactivate")
                        backup=history/(slug+"."+job);backup.mkdir(mode=0o700);directory(backup,private=True)
                        retire_runtime(python_runtime,backup/"python")
                        if record is not None:wait_idle(record["uid"])
                        checkpoint["runtime"]="disabled";journal(path,checkpoint)
                    if dns is not None:
                        phase("dns")
                        require(load(slug)==(target,state,occupied),"inventario mudou antes do DNS")
                        client,planned=dns;checkpoint["dns"]=apply(target,ips,client,planned,confirm=True);journal(path,checkpoint)
                    if record is not None:
                        phase("quarantine")
                        require_idle_uid(record["uid"])
                        result=quarantine(target,record["uid"],gid,job)
                        checkpoint.update(status="quarantined",quarantine=result);journal(path,checkpoint)
                        require(read_manifest(record_path)==record and not os.path.lexists(Path(site.root).parent),"conta mudou")
                        identity(site,record)
                        write_manifest(record_path,{**record,"status":"retired"})
                    phase("commit")
                    subprocess.run(["/usr/sbin/runuser","-u",inventory.PANEL,"--","/usr/bin/python3","-I","-B",
                                    str(Path(__file__).resolve()),"commit",slug,fingerprint,state],check=True,timeout=30,
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    inventory.safe_database(inventory.DATABASE)
                    with closing(inventory.connect(inventory.DATABASE,True)) as db:
                        require(db.execute("SELECT count(*) FROM sites WHERE slug=?",(slug,)).fetchone()[0]==0,"inventario ainda presente")
                    checkpoint["status"]="done";journal(path,checkpoint)
                    return checkpoint
                except BaseException:
                    checkpoint["status"]="review";journal(path,checkpoint);raise
        finally:os.close(account_fd)
    finally:os.close(fd)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("remove-local","remove","remove-resume","commit"));parser.add_argument("slug")
    parser.add_argument("fingerprint");parser.add_argument("job_or_state");parser.add_argument("--confirm",action="store_true");parser.add_argument("--domain");args=parser.parse_args()
    diagnostic={"reason":"inventory"}
    try:
        if args.action=="commit":
            require(not args.confirm and args.domain is None,"argumentos invalidos");commit_inventory(args.slug,args.fingerprint,args.job_or_state)
        else:
            require(args.confirm and (args.action=="remove-local" or args.domain is not None),"confirmacao administrativa obrigatoria");remove_site(args.slug,args.fingerprint,args.job_or_state,public=args.action in {"remove","remove-resume"},expected_domain=args.domain,resume=args.action=="remove-resume",diagnostic=diagnostic)
            print(json.dumps({"status":"done"},separators=(",",":")))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        if args.action!="commit":print(json.dumps({"status":"review","reason":diagnostic["reason"]},separators=(",",":")))
        sys.exit("FALHA: remocao recusada ou inconclusiva; revisar diario")


if __name__=="__main__":main()
