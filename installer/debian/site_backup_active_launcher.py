"""Hosting parent holds native Certbot locks through fixed scoped child.
On failure, prove child stopped, then recover only the exact original
publication; never resume/copy/replay the backup job. Preserve review data.
"""
import os,re,subprocess,fcntl,stat
from pathlib import Path
from site_backup_active_request import prepare,collect,contract,RESTORE_ACTIONS
from site_backup_active_unit import arguments,NAME
from site_backup_active_locks import collect as collect_locks,prove
from site_backup_active_boundary import material as source_material
from site_backup_active_runtime import published_runtime_health
from site_backup_active_maintenance import recover as recover_config
from site_backup_maintenance import HISTORY,exact_folder
from site_backup_transaction import digest
from site_removal_renewal import certbot_locks
from site_hosting_transaction import require,journal
from site_hosting_tls_transaction import read_record
from site_redis_maintenance import locked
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
