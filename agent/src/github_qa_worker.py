"""Independent, bounded QA updater queue. Never replay interrupted mutations."""
import fcntl,json,os,pwd,stat,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from server import QA_RESULTS,COMPONENT_QUEUE,JOB_ID,validate_qa
from site_data_worker import publish,read_request
sys.path.insert(0,str(ROOT/"installer/debian"))
from site_hosting_transaction import directory,require
from github_qa_deploy import deploy,LOCK,pending_jobs
from github_qa_credential import save,read_token
from github_qa_client import GithubQA
from github_qa_auto_runtime import configure_runtime,install_dropin,auto_tick,read,marker,RUNNING_NAME,report
from github_qa_schedule_config import change_schedule
from github_qa_schedule import default as default_schedule,daily
from release_compatibility import compatible_pair

STATE=QA_RESULTS;QUEUE=COMPONENT_QUEUE


def review_block(history):
    for folder in history.iterdir():
        directory(folder,private=True);marker=folder/"transaction.json"
        if not marker.exists():continue
        i=marker.lstat();require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and stat.S_IMODE(i.st_mode)==0o600 and i.st_size<=4096,"diario inseguro")
        value=json.loads(marker.read_text());require(value.get("status") in {"done","rolled_back"},"atualizacao anterior requer revisao")


def configure_schedule(params,history):
    # Same protected installation lock as the deploy operation. Both retained
    # releases must understand daily schedules before allowing this option.
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        i=os.fstat(fd);require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and not i.st_mode&0o022,"trava insegura")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def preflight():
            require(not pending_jobs(),"operacoes pendentes")
            compatible_pair(203)
            review_block(history)
        value=default_schedule() if params["mode"]=="interval" else daily(params["time"])
        return change_schedule(STATE,value,publish,preflight,confirm=True)
    finally:os.close(fd)


def process(path,uid):
    job=path.name.removesuffix(".qa-request");require(JOB_ID.fullmatch(job) is not None,"job invalido")
    result=STATE/(job+".json");history=STATE/"history";directory(history,private=True)
    if os.path.lexists(result):
        i=result.lstat();require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_gid==os.getegid() and stat.S_IMODE(i.st_mode)==0o640 and i.st_size<=4096,"resultado inseguro")
        value=json.loads(result.read_text())
        if value.get("status")=="running":publish(result,{"status":"review"})
        path.unlink(missing_ok=True);return
    jobdir=history/job;jobdir.mkdir(mode=0o700);directory(jobdir,private=True)
    publish(result,{"status":"running"})
    try:
        params=read_request(path,uid,validate_qa)
        if params["action"]=="configure":
            save(params["ciphertext"],confirm=True);value={"status":"done"}
        elif params["action"]=="check":
            value={"status":"done",**GithubQA(read_token()).latest((ROOT/"BUILD").read_text().strip())}
        elif params["action"] in {"auto-enable","auto-disable"}:
            configure_runtime(STATE,params["action"]=="auto-enable",publish,
                lambda:install_dropin(ROOT),lambda:GithubQA(read_token()).verify_access(),lambda:review_block(history))
            value={"status":"done"}
        elif params["action"]=="auto-schedule":
            configure_schedule(params,history);value={"status":"done"}
        else:
            review_block(history)
            approved=deploy(params["sha"],jobdir);value={"status":"done",**approved}
    except Exception:
        value={"status":"review"}
        marker=jobdir/"transaction.json"
        if marker.exists():
            try:
                i=marker.lstat()
                if stat.S_ISREG(i.st_mode) and i.st_uid==0 and stat.S_IMODE(i.st_mode)==0o600 and i.st_size<=4096 and json.loads(marker.read_text()).get("status")=="rolled_back":value={"status":"failed"}
            except (ValueError,OSError):pass
        # Never report raw exception or credential. Review blocks repeats.
    publish(result,value);path.unlink(missing_ok=True)
    print("QA update job",job,value["status"],flush=True)


def main():
    require(os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","root systemd obrigatorio")
    agent=pwd.getpwnam("vps-control-agent");info=STATE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==agent.pw_gid and stat.S_IMODE(info.st_mode)==0o750,"estado QA inseguro")
    info=QUEUE.lstat();require(stat.S_ISDIR(info.st_mode) and info.st_uid==agent.pw_uid and not info.st_mode&0o077,"fila invalida")
    history=STATE/"history";history.mkdir(mode=0o700,exist_ok=True);directory(history,private=True)
    for path in STATE.glob("*.json"):
        i=path.lstat()
        if JOB_ID.fullmatch(path.stem) and stat.S_ISREG(i.st_mode) and i.st_uid==0 and time.time()-i.st_mtime>86400 and not (QUEUE/(path.stem+".qa-request")).exists() and json.loads(path.read_text()).get("status") in {"done","failed"}:path.unlink()
    requests=sorted(path for path in QUEUE.glob("*.qa-request") if JOB_ID.fullmatch(path.name.removesuffix(".qa-request")))
    if read(STATE)["status"]=="installing" or marker(STATE/RUNNING_NAME):
        outcome=auto_tick(STATE,history,QUEUE,ROOT,publish,lambda:review_block(history))
        report(STATE,outcome,publish);return
    if requests:process(requests[0],agent.pw_uid)
    else:
        outcome=auto_tick(STATE,history,QUEUE,ROOT,publish,lambda:review_block(history))
        report(STATE,outcome,publish)


if __name__=="__main__":main()
