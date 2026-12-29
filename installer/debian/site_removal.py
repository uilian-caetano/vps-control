"""Conservative removal transaction for local, unpublished sites.

Public site teardown requires verified resource/DNS/SSL adapters before this
entry point can accept it. No permanent file deletion is performed here.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_publication_inventory import snapshot,load
from site_publication_journal import PublicationJournal,JOB
from site_hosting_transaction import require,directory,journal
from site_removal_quarantine import quarantine

FP=re.compile(r"[0-9a-f]{64}\Z")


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
           "/var/lib/vps-control-hosting/tls-"+slug+".json"]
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


def remove_local(slug,fingerprint,job):
    import fcntl,grp
    import activate_hosting_site as hosting
    import bind_site_inventory as inventory
    from provision_site_account import read_manifest,manifest_path,verify,state_lock,write_manifest,identity
    require(os.geteuid()==0 and isinstance(fingerprint,str) and FP.fullmatch(fingerprint) and isinstance(job,str) and JOB.fullmatch(job),"requisicao invalida")
    fd=os.open(hosting.LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd);require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and not info.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        account_fd=state_lock()
        try:
            target,state,_=load(slug)
            require(target.fingerprint==fingerprint and target.site.local and state in {"draft","reserved"},"somente site local nao publicado nesta etapa")
            require_no_runtime(target)
            pub=PublicationJournal(target).read()
            require(pub is None or (pub["status"]=="done" and state=="reserved"),"publicacao pendente ou incerta")
            record_path=manifest_path(slug);site=target.site;record=None
            if state=="reserved":
                record=read_manifest(record_path);verify(site,record);require_idle_uid(record["uid"])
            else:
                require(not os.path.lexists(record_path) and not os.path.lexists(Path(site.root).parent),"rascunho possui recursos; revisar")
            history=hosting.STATE/"removal";history.mkdir(mode=0o700,exist_ok=True);directory(history,private=True)
            path=history/(slug+".json");require(not os.path.lexists(path),"remocao anterior exige revisao")
            checkpoint={"slug":slug,"domain":site.domain,"fingerprint":fingerprint,"job":job,"status":"preparing","quarantine":None}
            journal(path,checkpoint,initial=True)
            try:
                if record is not None:
                    require_idle_uid(record["uid"])
                    result=quarantine(target,record["uid"],grp.getgrnam("www-data").gr_gid,job)
                    checkpoint.update(status="quarantined",quarantine=result);journal(path,checkpoint)
                    require(read_manifest(record_path)==record and not os.path.lexists(Path(site.root).parent),"conta mudou")
                    identity(site,record)
                    write_manifest(record_path,{**record,"status":"retired"})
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
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("remove-local","commit"));parser.add_argument("slug")
    parser.add_argument("fingerprint");parser.add_argument("job_or_state");parser.add_argument("--confirm",action="store_true");args=parser.parse_args()
    try:
        if args.action=="commit":
            require(not args.confirm,"argumentos invalidos");commit_inventory(args.slug,args.fingerprint,args.job_or_state)
        else:
            require(args.confirm,"confirmacao administrativa obrigatoria");remove_local(args.slug,args.fingerprint,args.job_or_state)
            print("OK site local removido; arquivos mantidos em quarentena privada")
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):sys.exit("FALHA: remocao recusada ou inconclusiva; revisar diario")


if __name__=="__main__":main()
