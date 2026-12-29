"""Single bounded SFTP action from the agent, no arbitrary command or replay."""
import json,os,pwd,stat,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from server import SFTP_RESULTS,COMPONENT_QUEUE,JOB_ID,validate_sftp
from site_data_worker import publish,read_request
sys.path.insert(0,str(ROOT/'installer/debian'))
from site_sftp_lifecycle import mutate,histories,Runtime
from site_sftp_identity import STATE as REGISTRY_STATE
from site_sftp_store import read_registry
from site_hosting_transaction import require,TransactionError

STATE=SFTP_RESULTS;QUEUE=COMPONENT_QUEUE


def publish_registry(state=STATE):
    histories(REGISTRY_STATE);records=read_registry(REGISTRY_STATE);Runtime().verify(records)
    publish(Path(state)/'registry.json',{'status':'ready','records':[{'slug':r['slug'],'fingerprint':r['fingerprint']} for r in records]})


def process(path,uid):
    job=path.name.removesuffix('.sftp-request');require(JOB_ID.fullmatch(job),'job invalido');result=STATE/(job+'.json')
    if os.path.lexists(result):
        i=result.lstat();require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_gid==os.getegid() and i.st_nlink==1 and stat.S_IMODE(i.st_mode)==0o640 and i.st_size<=4096,'resultado inseguro')
        previous=json.loads(result.read_text())
        if previous.get('status')=='running':publish(result,{'status':'review'});publish(STATE/'registry.json',{'status':'review','records':[]})
        path.unlink(missing_ok=True);return
    try:
        params=read_request(path,uid,validate_sftp);publish(result,{'status':'running'})
        value=mutate(params['slug'],params['fingerprint'],params.get('key'),job,confirm=True)
        require(value.get('status')=='done' and type(value.get('changed')) is bool,'resultado SFTP divergente')
        publish_registry(STATE);value={'status':'done'}
    except Exception as error:
        # Protected service logs stay useful without recording request data.
        cause=error
        for _ in range(4):
            print("SFTP guard",type(cause).__name__,str(cause) if isinstance(cause,TransactionError) else "",flush=True)
            if cause.__cause__ is None:break
            cause=cause.__cause__
        value={'status':'review'}
        try:publish_registry(STATE)
        except Exception:publish(STATE/'registry.json',{'status':'review','records':[]})
    publish(result,value);path.unlink(missing_ok=True);print('SFTP job',job,value['status'],flush=True)


def main():
    require(os.geteuid()==0 and Path('/proc/1/comm').read_text().strip()=='systemd','root/systemd obrigatorio');agent=pwd.getpwnam('vps-control-agent')
    i=STATE.lstat();require(stat.S_ISDIR(i.st_mode) and i.st_uid==0 and i.st_gid==agent.pw_gid and stat.S_IMODE(i.st_mode)==0o750,'estado SFTP inseguro')
    i=QUEUE.lstat();require(stat.S_ISDIR(i.st_mode) and i.st_uid==agent.pw_uid and not i.st_mode&0o077,'fila SFTP invalida')
    for path in STATE.glob('*.json'):
        i=path.lstat()
        if JOB_ID.fullmatch(path.stem) and stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and time.time()-i.st_mtime>86400 and not (QUEUE/(path.stem+'.sftp-request')).exists() and json.loads(path.read_text()).get('status') in {'done','failed'}:path.unlink()
    requests=sorted(p for p in QUEUE.glob('*.sftp-request') if JOB_ID.fullmatch(p.name.removesuffix('.sftp-request')))
    if requests:process(requests[0],agent.pw_uid)

if __name__=='__main__':main()
