"""Hosting parent holds native Certbot locks through fixed scoped child.
On failure, prove child stopped, then recover only the exact original
publication; never resume/copy/replay the backup job. Preserve review data.
"""
import os,re,subprocess,fcntl,stat,sys,json
from pathlib import Path
if __name__=="__main__":
    sys.path.insert(0,"/opt/vps-control-panel/installer/debian")
from site_backup_active_request import prepare,collect,contract,receipts,RESTORE_ACTIONS
from site_backup_active_unit import arguments,NAME
from site_backup_active_locks import collect as collect_locks,prove,collect_review,prove_review,REVIEW
from site_backup_active_boundary import material as source_material
from site_backup_active_runtime import published_runtime_health
from site_backup_active_maintenance import recover as recover_config,verify_saved,record_for
from site_backup_maintenance import HISTORY,ARCHIVES,STAGE,exact_folder,private_storage
from site_backup_transaction import digest,plan
from site_removal_renewal import certbot_locks
from site_hosting_transaction import require,journal
from site_hosting_tls_transaction import read_record
from site_redis_maintenance import locked
from site_dependency_maintenance import service_proof
from site_backup_inventory import inspected
from activate_hosting_site import syntax,reload_services
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8","HOME":"/nonexistent"}
CGROUP=Path("/sys/fs/cgroup/system.slice")/NAME

def child_stopped(*,name=NAME):
    from site_backup_active_restore_unit import NAME as RESTORE_NAME
    require(name in (NAME,RESTORE_NAME),"unidade ativa inválida")
    cgroup=CGROUP if name==NAME else Path("/sys/fs/cgroup/system.slice")/name
    result=subprocess.run(["/usr/bin/systemctl","show","--all","-p","ActiveState","-p","LoadState","-p","MainPID",name],
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,env=ENV,text=True)
    values=dict(line.split("=",1) for line in result.stdout.splitlines() if "=" in line)
    loaded=(result.returncode==0 and set(values)=={"ActiveState","LoadState","MainPID"}
            and values["LoadState"]=="loaded" and values["ActiveState"] in ("inactive","failed") and values["MainPID"]=="0")
    collected=(values.get("LoadState")=="not-found" and values.get("ActiveState")=="inactive"
               and set(values)<={"ActiveState","LoadState","MainPID"} and values.get("MainPID","0")=="0"
               and not os.path.lexists(cgroup) and result.returncode in (0,1))
    require(loaded or collected,"worker de backup ativo ainda não comprovado inativo")
    require(not os.path.lexists(cgroup) or not (cgroup/"cgroup.procs").read_text().strip(),"processo de backup ativo ainda existe")
    return True

def recovery_locked(job,action):
    """Only recovery of previously journaled exact publication, no new job.
    An expired/replaced queue or disabled updater must not strand a site.
    Existing global lock excludes updater/component/hosting mutation.
    """
    from release_compatibility import APP,compatible_pair
    from site_publication_journal import JOB
    from activate_hosting_site import LOCK
    from provision_site_account import state_lock
    require(os.geteuid()==0 and Path(__file__).resolve().parent==APP/"installer/debian"
            and JOB.fullmatch(job) and Path("/proc/1/comm").read_text().strip()=="systemd",
            "recuperação exige release QA instalada")
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);account=None
    try:
        st=os.fstat(fd);require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_nlink==1 and not st.st_mode&0o022,
                               "trava de recuperação insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock()
        require(not os.path.lexists("/var/lib/vps-control-qa-updater/auto-running"),"atualização QA em curso")
        return action(compatible_pair(260))
    finally:
        if account is not None:os.close(account)
        os.close(fd)

def recover(params,job,proof):
    require(params["action"]=="backup-active-apply" and prove(proof) and child_stopped(),"recuperação ativa não comprovada")
    def action(pair):
        slug=params["slug"];fp=params["fingerprint"];compact=job.replace("-","");folder=HISTORY/compact
        def healthy():
            try:
                value,http=source_material(slug,fp,native_locks_proven=lambda:prove(proof))
                return published_runtime_health(slug,http)
            except (RuntimeError,OSError,ValueError,subprocess.SubprocessError):return False
        if not os.path.lexists(folder):
            require(healthy(),"site original não comprovado");return True
        exact_folder(folder,0o700);tx=read_record(folder/"transaction.json")
        expected=tx.get("plan")
        require(tx.get("job")==compact and type(expected) is dict and digest(expected)==params["approval"]
                and expected["site"].get("slug")==slug and expected["site"].get("runtime")=="php",
                "diário de backup ativo não corresponde à aprovação")
        paused=folder/"http"
        if not os.path.lexists(paused) or not os.path.lexists(paused/"deactivation.json"):
            # Before the private journal was committed, no configuration
            # mutation is authorized. Prove exact original state, no writes.
            require(healthy(),"site original não comprovado");return True
        # Reconstruct canonical config from current inventory and prove exact
        # old metadata even if the stopped child unlinked only some files.
        current,http=source_material(slug,fp,native_locks_proven=lambda:prove(proof),recovery_backup=paused)
        require(digest(current)==expected["source"],"origem de recuperação diverge do plano")
        def boundary():
            now,_=source_material(slug,fp,native_locks_proven=lambda:prove(proof),recovery_backup=paused)
            return digest(now)==expected["source"] and child_stopped()
        return recover_config(http,http["maintenance"],paused,boundary=boundary,syntax=syntax,reload_services=reload_services,prove_active=healthy,parent_recovery=True)
    return recovery_locked(job,action)

def selected_arguments(params,job):
    if params["action"] in RESTORE_ACTIONS:
        from site_backup_active_restore_unit import arguments as restore_arguments
        return restore_arguments(params["slug"],job)
    return arguments(params["slug"],job)

def selected_stopped(params):
    if params["action"] in RESTORE_ACTIONS:
        from site_backup_active_restore_unit import NAME as restore_name
        return child_stopped(name=restore_name)
    return child_stopped()

def selected_recover(params,job,proof):
    if params["action"] in RESTORE_ACTIONS:
        from site_backup_active_restore_recovery import recover as restore_recover
        return restore_recover(params,job,proof,stopped=lambda:selected_stopped(params),recovery_locked=recovery_locked)
    return recover(params,job,proof)

def launch(params,job,queue,*,runner=subprocess.run):
    contract(params)
    with certbot_locks():
        proof=collect_locks()
        path,row=prepare(params,job,queue,proof)
        try:
            proc=runner(selected_arguments(params,job),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,timeout=325 if params["action"] in RESTORE_ACTIONS else 265,env=ENV,check=False)
            require(proc.returncode==0,"worker de backup ativo recusou operação")
            value=collect(path,row)
            require(prove(proof),"locks perdidos ao coletar backup")
            return value
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
            if params["action"].endswith("-apply"):
                try:
                    require(selected_recover(params,job,proof),"site anterior não comprovado")
                    # Preserve actual backup transaction as review instead of
                    # pretending an interrupted archive was rolled back.
                    journal(path,{**row,"phase":"recovered"})
                except BaseException:raise RuntimeError("backup ativo e recuperação exigem revisão") from exc
            elif selected_stopped(params):
                current=read_record(path)
                require(current.get("phase") in ("prepared","running","refused") and current.get("request")==row["request"]
                        and current.get("queue")==row["queue"] and current.get("native")==row["native"],"recibo de plano inconclusivo")
                journal(path,{**row,"phase":"refused"})
            raise RuntimeError("backup ativo recusado; nenhuma nova cópia confirmada") from exc

def recover_interrupted(job,queue=None):
    """Recover only previously authorized original publication after parent loss.
    Queue identity must match the protected request before treating the result
    as that job. Native locks are reacquired; a still-running child or another
    Certbot process blocks recovery until a later maintenance pass. No backup
    launch or overwrite of unknown files is performed.
    """
    from site_backup_active_request import REQUESTS,result_contract
    from site_backup_restore_request import queue_proof
    from site_publication_journal import JOB
    require(type(job) is str and JOB.fullmatch(job),"job de recuperação inválido")
    path=REQUESTS/(job+".json")
    if not os.path.lexists(path):
        # A running projection alone cannot authorize any site/config changes.
        return {"status":"review"}
    exact_folder(REQUESTS,0o700);row=read_record(path)
    require(row.get("version")==1 and row.get("job")==job,"recibo interrompido divergente")
    saved=queue_proof(row.get("queue"));matched=queue is not None and saved==queue_proof(queue)
    params=contract(row["request"])
    if row["phase"]=="done":
        # No success projection to an unrelated replacement request.
        if not matched:return {"status":"review"}
        return {"status":"done","result":result_contract(params,row["result"])}
    if row["phase"] in ("refused","recovered"):return {"status":"review"}
    require(row["phase"] in ("prepared","running","review"),"recibo ativo anterior inconclusivo")
    # No state change while another process might still own the site.
    with certbot_locks():
        current=read_record(path);require(current==row,"recibo ativo mudou")
        proof=collect_locks();require(selected_stopped(params),"worker anterior ainda ativo")
        if params["action"].endswith("-apply"):
            require(selected_recover(params,job,proof),"recuperação anterior não comprovada")
        updated={**row,"phase":"recovered" if params["action"].endswith("-apply") else "refused"}
        journal(path,updated)
    return {"status":"review"}


# The operator CLI must never pretend to be the hosting queue parent.
# A separate fixed one-shot unit proves its own cgroup and native locks,
# permits no site/config writes, and only exposes the selected receipt folder
# as writable for the separately confirmed apply. Native Certbot lock dirs
# are writable solely for Certbot's existing lock acquisition/release.
REVIEW_ENTRY="/opt/vps-control-panel/installer/debian/site_backup_active_launcher.py"
REVIEW_NAME=REVIEW.rsplit("/",1)[1]
REVIEW_PATHS=("/run/lock","/var/lib/vps-control-sites/.lock","/etc/letsencrypt",
              "/var/lib/letsencrypt","/var/log/letsencrypt")
REVIEW_PROPERTIES=("Type=oneshot","TimeoutStartSec=60","TimeoutStopSec=5","KillMode=control-group",
                   "UMask=0077","NoNewPrivileges=yes","PrivateTmp=yes","PrivateDevices=yes",
                   "ProtectHome=yes","ProtectSystem=strict","ProtectControlGroups=yes","ProtectKernelTunables=yes",
                   "ProtectKernelModules=yes","RestrictNamespaces=yes",
                   "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK","IPAddressDeny=any",
                   "IPAddressAllow=localhost","MemoryMax=128M","MemorySwapMax=0","MemoryZSwapMax=0",
                   "TasksMax=8","CapabilityBoundingSet=CAP_DAC_OVERRIDE")

def review_paths(job,applying):
    from site_publication_journal import JOB
    require(type(job) is str and JOB.fullmatch(job) and type(applying) is bool,"job de revisão inválido")
    return (*REVIEW_PATHS,str(HISTORY/job.replace("-",""))) if applying else REVIEW_PATHS

def review_mount_scope(raw,job,applying):
    allowed=review_paths(job,applying);rows={}
    protected=("/etc","/srv","/opt","/var/lib/vps-control-hosting","/var/lib/vps-control-sites")
    for line in raw.splitlines():
        f=line.split();require(len(f)>8 and "-" in f,"mount de revisão inconclusivo")
        point=f[4];flags=set(f[5].split(","))
        if point in ("/",*allowed):rows.setdefault(point,[]).append(flags)
        require(not any(point==p or point.startswith(p+"/") for p in protected)
                or "rw" not in flags or point in allowed,"mount de revisão gravável fora do escopo")
    require(len(rows.get("/",[]))==1 and "ro" in rows["/"][0],"raiz de revisão gravável")
    for path in allowed:
        require(len(rows.get(path,[]))==1 and "rw" in rows[path][0],"mount de revisão divergente")
    return True

def review_scope(job,applying):
    require(os.getresuid()==os.getresgid()==(0,0,0) and
            Path("/proc/self/cgroup").read_text().splitlines()==["0::"+REVIEW],"unidade de revisão obrigatória")
    fields=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(fields["NoNewPrivs"].strip()=="1" and
            all(int(fields[k],16)==2 for k in ("CapEff","CapPrm","CapBnd")) and
            all(int(fields[k],16)==0 for k in ("CapInh","CapAmb")),"capacidades de revisão divergentes")
    return review_mount_scope(Path("/proc/self/mountinfo").read_text(),job,applying)

def review_arguments(operation,job,domain,approval):
    from site_specs import domain_name
    from site_backup_transaction import SHA
    require(type(domain) is str and domain_name(domain)==domain and
            (operation=="plan" and approval is None or operation=="apply" and
             type(approval) is str and SHA.fullmatch(approval)),"pedido de revisão inválido")
    paths=review_paths(job,operation=="apply")
    return ["/usr/bin/systemd-run","--wait","--collect","--pipe","--unit="+REVIEW_NAME,
            *["--property="+p for p in (*REVIEW_PROPERTIES,"ReadWritePaths="+" ".join(paths))],
            "/usr/bin/python3","-I","-B",REVIEW_ENTRY,"--worker",operation,job,domain,
            *([approval] if approval is not None else [])]

def review_cli(operation,job,domain,approval):
    require(os.geteuid()==0 and Path(__file__).resolve()==Path(REVIEW_ENTRY),"CLI instalada de revisão obrigatória")
    proc=subprocess.run(review_arguments(operation,job,domain,approval),stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=70,env=ENV,check=True,text=True)
    result=json.loads(proc.stdout)
    from site_backup_transaction import SHA
    require(type(result) is dict and result.get("job")==job and result.get("site")==domain and
            (operation=="plan" and set(result)=={"job","site","approval"} and
             type(result["approval"]) is str and SHA.fullmatch(result["approval"]) or
             operation=="apply" and result=={"job":job,"site":domain,"status":"rolled_back","original_preserved":True}),
            "recibo isolado de revisão divergente")
    return result

def reconciliation_material(job,domain,proof):
    """Narrow operator-only review of a proven pre-capture maintenance failure.

    Never clear a generic review, discard a candidate or replay the old job.
    The historical parent recovery succeeded and the exact old site must still
    be healthy. No assets record, staging, artifact or unregistered ciphertext
    may exist. The original review is preserved in a separate immutable receipt.
    """
    from site_publication_journal import JOB
    from site_backup_active_restore_unit import NAME as RESTORE_NAME
    require(JOB.fullmatch(job) and prove_review(proof) and child_stopped() and
            child_stopped(name=RESTORE_NAME),"revisão sem trabalhadores inativos/locks")
    rows=receipts()
    matches=[row for row in rows if row["job"]==job]
    require(len(matches)==1 and all(row["phase"] in ("done","refused","recovered") for row in rows),
            "pedido anterior inconclusivo")
    row=matches[0];params=contract(row["request"])
    require(row["phase"]=="recovered" and params["action"]=="backup-active-apply",
            "recuperação anterior não confirmada")
    compact=job.replace("-","");folder=HISTORY/compact;exact_folder(folder,0o700)
    names={path.name for path in folder.iterdir()}
    require(names in ({"transaction.json","http"},{"transaction.json","http","reconciliation.json"}) and
            not os.path.lexists(STAGE/compact),"captura ou evidência desconhecida exige revisão")
    tx_path=folder/"transaction.json";tx=read_record(tx_path);expected=tx.get("plan")
    require(set(tx)=={"version","job","phase","plan"} and tx["version"]==1 and tx["job"]==compact
            and tx["phase"]=="review" and type(expected) is dict and
            plan({k:v for k,v in expected.items() if k not in ("version","action")})==expected
            and digest(expected)==params["approval"] and expected["admitted_bytes"]==params["admitted_bytes"]
            and expected["site"]["slug"]==params["slug"] and expected["site"]["domain"]==domain
            and expected["site"]["runtime"]=="php","diário ou confirmação de revisão divergente")
    paused=folder/"http";exact_folder(paused,0o700)
    require({p.name for p in paused.iterdir()}=={"nginx.conf","fpm.conf","maintenance.conf",
            "deactivation.json","recovery.json","recovery-parent.json"},"evidência de manutenção divergente")
    source,http=source_material(params["slug"],params["fingerprint"],native_locks_proven=lambda:prove_review(proof))
    body=http["maintenance"];saved=verify_saved(http,body,paused)
    parent=read_record(paused/"recovery-parent.json");child=read_record(paused/"recovery.json")
    require(saved==record_for(http,body,"review") and child==record_for(http,body,"review")
            and parent==record_for(http,body,"done"),"recuperação parental exata não comprovada")
    require(source["site"]==expected["site"] and digest(source)==expected["source"]
            and private_storage()==expected["destination"] and digest(service_proof())==expected["services"]
            and published_runtime_health(params["slug"],http) and prove_review(proof),
            "origem anterior ou serviços protegidos divergentes")
    # Project ONLY this already-proved exact record as rolled_back in an
    # in-memory inventory check: all other history and every archive on disk
    # must still be accounted for. This never writes the candidate or history.
    rolled={**tx,"phase":"rolled_back"}
    def reader(path):
        current=read_record(path)
        if path==tx_path:
            require(current==tx,"diário de revisão mudou");return rolled
        return current
    inspected(expected["site"],HISTORY,ARCHIVES,reader=reader)
    record={"version":1,"operation":"pre-capture-review","original":tx,
            "request":digest(row),"parent_recovery":digest(parent)}
    marker=folder/"reconciliation.json"
    if os.path.lexists(marker):
        require(read_record(marker)==record,"recibo de revisão anterior divergente")
    require(prove_review(proof) and child_stopped() and child_stopped(name=RESTORE_NAME) and
            read_record(tx_path)==tx,"evidência de revisão mudou")
    return folder,record,rolled

def reconcile_pre_capture(job,domain,approval=None):
    """Plan by default; apply only a separately approved exact proof."""
    from site_backup_transaction import SHA
    require(approval is None or (type(approval) is str and SHA.fullmatch(approval)),
            "aprovação de revisão inválida")
    require(review_scope(job,approval is not None),"coordenador de revisão não comprovado")
    with certbot_locks():
        proof=collect_review()
        def action(_pair):
            folder,record,rolled=reconciliation_material(job,domain,proof)
            token=digest(record)
            if approval is None:return {"job":job,"site":domain,"approval":token}
            require(approval==token,"plano de revisão mudou")
            marker=folder/"reconciliation.json"
            if not os.path.lexists(marker):journal(marker,record,initial=True)
            require(read_record(marker)==record and prove_review(proof),"recibo de revisão não comprovado")
            journal(folder/"transaction.json",rolled)
            require(read_record(folder/"transaction.json")==rolled,"revisão não registrada")
            return {"job":job,"site":domain,"status":"rolled_back","original_preserved":True}
        return recovery_locked(job,action)

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Revisão de backup ativo recuperado antes da captura")
    parser.add_argument("--worker",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("operation",choices=("plan","apply"))
    parser.add_argument("job");parser.add_argument("domain");parser.add_argument("approval",nargs="?")
    args=parser.parse_args()
    require((args.operation=="plan" and args.approval is None) or
            (args.operation=="apply" and args.approval is not None),"confirmação de revisão obrigatória")
    try:
        if args.worker:
            require(Path(__file__).resolve()==Path(REVIEW_ENTRY),"worker instalado obrigatório")
            value=reconcile_pre_capture(args.job,args.domain,args.approval)
        else:value=review_cli(args.operation,args.job,args.domain,args.approval)
        print(json.dumps(value,ensure_ascii=True))
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
        raise SystemExit("Revisão recusada; histórico preservado.") from None
