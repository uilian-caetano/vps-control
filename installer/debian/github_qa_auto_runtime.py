"""Root-only scheduling state for the same independent QA queue worker.

The service is serialized by systemd; the auto-running marker rejects new
agent jobs during unattended checks/deployments. No new daemon or listener.
"""
import json,os,shutil,stat,subprocess,time,uuid
from pathlib import Path
from github_qa_auto import default,validate,configure,due,defer,begin,finish,pause,MIN_FREE_BYTES
from github_qa_schedule import default as default_schedule,validate as validate_schedule,in_window
from github_qa_client import GithubQA
from github_qa_credential import read_token
from github_qa_deploy import deploy,pending_jobs,checked_prepared
from site_hosting_transaction import create,directory,require,sync_directory,check_file

STATE_NAME="auto.json"
REPORT_NAME="auto-health.json"
SCHEDULE_NAME="auto-schedule.json"
REPORT_STATES={"done","blocked","current","check_failed","disk","busy","outside_window"}
ENABLE_NAME="auto-enabled"
RUNNING_NAME="auto-running"
MARKER=b"qa-only\n"
DROPIN="vps-control-qa-updater.service.d"
DROPIN_FILE="50-vps-control-auto.conf"


def metadata(path,mode):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_gid==os.getegid() and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==mode,"estado automatico inseguro")
    return info


def read(state):
    path=Path(state)/STATE_NAME
    if not os.path.lexists(path):return default()
    info=metadata(path,0o640);require(info.st_size<=4096,"estado automatico grande")
    return validate(json.loads(path.read_text()))


def read_schedule(state):
    path=Path(state)/SCHEDULE_NAME
    if not os.path.lexists(path):return default_schedule()
    info=metadata(path,0o640);require(0<info.st_size<=1024,"agenda automatica insegura")
    return validate_schedule(json.loads(path.read_text()))


def marker(path):
    if not os.path.lexists(path):return False
    info=metadata(path,0o640);require(info.st_size==len(MARKER) and path.read_bytes()==MARKER,"marcador automatico divergente")
    return True


def remove_marker(path):
    if marker(path):path.unlink();sync_directory(path.parent)


def add_marker(path):
    create(path,MARKER,0o640);sync_directory(path.parent)


def save(state,value,publish):
    validate(value);path=Path(state)/STATE_NAME
    if os.path.lexists(path):metadata(path,0o640)
    publish(path,value);require(read(state)==value,"estado automatico divergente")



def report(state,outcome,publish,*,now=None):
    """Group-readable diagnostic projection; no SHA, secrets or raw errors."""
    if outcome not in REPORT_STATES:return
    state=Path(state);path=state/REPORT_NAME;now=int(time.time()) if now is None else now
    previous=None
    if os.path.lexists(path):
        i=metadata(path,0o640);require(i.st_size<=4096,"relatorio automatico grande")
        previous=json.loads(path.read_text())
    value={"status":outcome,"checked_at":now}
    # Busy may persist across 20-second ticks: do not rewrite unchanged state.
    if outcome=="busy" and isinstance(previous,dict) and previous.get("status")==outcome:return
    publish(path,value);metadata(path,0o640)


def configure_runtime(state,enabled,publish,ensure_dropin,verify_token,review,*,now=None):
    state=Path(state);old=read(state);flag=state/ENABLE_NAME;running=state/RUNNING_NAME
    require(type(enabled) is bool and not marker(running),"operacao automatica em curso")
    schedule=read_schedule(state) if enabled else default_schedule()
    value=configure(old,enabled,int(time.time()) if now is None else now,schedule=schedule)
    if enabled:
        review();verify_token();ensure_dropin()
        if marker(flag):remove_marker(flag)
        save(state,value,publish)
        try:add_marker(flag)
        except BaseException:
            save(state,configure(value,False,int(time.time()) if now is None else now),publish);raise
    else:
        remove_marker(flag);save(state,value,publish)
    return value


def install_dropin(app,*,unit_root=Path('/etc/systemd/system'),run=None):
    """Never replace an unknown admin unit; only install the exact optional condition."""
    app=Path(app);unit_root=Path(unit_root);directory(unit_root)
    base=unit_root/'vps-control-qa-updater.service'
    expected=(app/'installer/templates/vps-control-qa-updater.service').read_bytes()
    check_file(base,expected)
    body=(app/'installer/templates'/DROPIN_FILE).read_bytes()
    folder=unit_root/DROPIN
    if not os.path.lexists(folder):folder.mkdir(mode=0o755);folder.chmod(0o755);sync_directory(unit_root)
    directory(folder);require(stat.S_IMODE(folder.stat().st_mode)==0o755,"drop-in inseguro")
    target=folder/DROPIN_FILE;created=False
    if os.path.lexists(target):check_file(target,body)
    else:create(target,body,0o644);created=True;sync_directory(folder)
    runner=run or (lambda:subprocess.run(['/usr/bin/systemctl','daemon-reload'],check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
    try:runner();check_file(target,body)
    except BaseException:
        if created:check_file(target,body);target.unlink();sync_directory(folder);runner()
        raise


def auto_tick(state,history,queue,app,publish,review,*,now=None,free=None,latest=None,apply=None,busy=None):
    """One bounded check, with durable attempt state before any installation."""
    live_clock=now is None
    state,history,queue,app=map(Path,(state,history,queue,app));now=int(time.time()) if live_clock else now
    flag=state/ENABLE_NAME;running=state/RUNNING_NAME;value=read(state)
    if value['status']=='installing' or marker(running):
        # Service restart/interruption: never replay a mutation or stale job.
        if value['status']=='installing':save(state,finish(value,False,now),publish)
        elif value['enabled']:save(state,pause(value),publish)
        remove_marker(flag);remove_marker(running);return 'blocked'
    if not marker(flag):return 'disabled'
    if not value['enabled']:remove_marker(flag);return 'disabled'
    try:schedule=read_schedule(state)
    except (OSError,RuntimeError,ValueError,TypeError):
        save(state,pause(value),publish);remove_marker(flag);return 'blocked'
    free=shutil.disk_usage(state).free if free is None else free
    # Both state and installed application filesystem must have margin.
    if now<value['next_check']:return 'waiting'
    # A missed daily window never turns into an unexpected daytime deploy.
    if not in_window(schedule,value['next_check'],now):
        save(state,defer(value,now,schedule=schedule),publish);return 'outside_window'
    if min(free,shutil.disk_usage(app).free)<MIN_FREE_BYTES:
        save(state,defer(value,now,schedule=schedule),publish);return 'disk'
    if not due(value,now,free):return 'waiting'
    busy=busy or pending_jobs
    if busy() or any(queue.glob('*.qa-request')):return 'busy'
    try:review()
    except Exception:save(state,pause(value),publish);remove_marker(flag);return 'blocked'
    add_marker(running)
    try:
        # Close the enqueue race: after the marker no other agent mutation may enter.
        if busy() or any(queue.glob('*.qa-request')):return 'busy'
        current=(app/'BUILD').read_text().strip()
        prepared=None;client=None
        try:
            if latest is None:
                client=GithubQA(read_token())
                candidate,prepared=client.latest_package(current)
            else:
                # In-process test seam. Never accept a fake candidate with a
                # production installer or derive data from a panel request.
                require(apply is not None,"candidato de teste sem executor")
                candidate=latest(current)
        except Exception:save(state,defer(value,now,schedule=schedule),publish);return 'check_failed'
        if not isinstance(candidate,dict) or candidate.get('latest') is not True or candidate.get('sha')==value['last_sha'] or (value['last_build'] is not None and isinstance(candidate.get('build'),str) and candidate['build']<=value['last_build']):
            save(state,defer(value,now,schedule=schedule),publish);return 'current'
        try:
            if client is not None:
                approved,archive=checked_prepared(candidate["sha"],prepared)
                require(archive["build"]==candidate["build"],"build preparada divergente")
                # Verify the exact same CI/artifact metadata immediately before
                # recording an attempt. Do not download the ZIP a second time.
                require(client.approved(candidate["sha"])==approved,"aprovação de artefato mudou")
            now=int(time.time()) if live_clock else now
            if not in_window(schedule,value['next_check'],now):
                save(state,defer(value,now,schedule=schedule),publish);return 'outside_window'
            if busy() or any(queue.glob('*.qa-request')):return 'busy'
            attempt=begin(value,candidate,current,now)
        except Exception:save(state,defer(value,now,schedule=schedule),publish);return 'check_failed'
        save(state,attempt,publish)
        job=history/str(uuid.uuid4());job.mkdir(mode=0o700);directory(job,private=True)
        try:
            result=(apply(candidate['sha'],job) if apply is not None else deploy(candidate['sha'],job,prepared=prepared))
            require(result=={'sha':candidate['sha'],'build':candidate['build']},'resultado automatico divergente')
        except Exception:
            save(state,finish(attempt,False,now),publish);remove_marker(flag);return 'blocked'
        save(state,finish(attempt,True,now,schedule=schedule),publish);return 'done'
    finally:remove_marker(running)
