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
from site_sftp_mixed_inventory import site_for
from site_sftp_store import read_registry
from site_sftp_mixed_store import read_registry as read_mixed
from site_sftp_password_store import read as read_passwords
from site_sftp_mixed_lifecycle import mutate as mutate_mixed,Runtime as MixedRuntime,CONFIG,recover_first_grant
from site_sftp_password_ready import check as readiness
from site_sftp_alias_coordinator import committed as login_generation,ready as short_ready,Runtime as AliasRuntime
from site_sftp_alias_assets import read_names
from site_sftp_alias_store import FILE as LOGIN_STATE
from site_hosting_transaction import require,TransactionError

STATE=SFTP_RESULTS;QUEUE=COMPONENT_QUEUE


def password_available():
    try:return readiness() is True
    except Exception:return False  # invalid root proof never authorizes password use


def publish_registry(state=STATE):
    histories(REGISTRY_STATE);records=read_mixed(REGISTRY_STATE)
    ready=password_available()
    generation=login_generation(REGISTRY_STATE)
    if generation is not None or ready or any(r["method"]=="password" for r in records):
        hashes=read_passwords(CONFIG,records)
        names={}
        if generation is not None:
            AliasRuntime().verify(generation,hashes);names=read_names(generation["names"],records)
        else:MixedRuntime().verify(records,hashes)
        metadata=[{"slug":r["slug"],"method":r["method"],**({"fingerprint":r["fingerprint"]} if r["method"]=="key" else {}),
                   **({"login":names[r["slug"]][3]} if r["slug"] in names else {})}
                  for r in records]
        if generation is not None:
            from site_sftp_private_runtime import metadata as private_metadata
            for r,m in zip(records,metadata):
                site=site_for(r)
                from site_sftp_plan import ROOT as CHROOT
                if os.path.lexists(Path(CHROOT)/site.user/'private'):
                    export=private_metadata(site,r["uid"],r["gid"])
                    require(export is not None,"projeção privada sem recibo")
                    m["private_export"]=export
        publish(Path(state)/"registry.json",{"status":"ready","password_ready":ready,"records":metadata})
    else:
        legacy=read_registry(REGISTRY_STATE);Runtime().verify(legacy)
        publish(Path(state)/"registry.json",{"status":"ready","records":[{"slug":r["slug"],"fingerprint":r["fingerprint"]} for r in legacy]})


def process(path,uid):
    job=path.name.removesuffix('.sftp-request');require(JOB_ID.fullmatch(job),'job invalido');result=STATE/(job+'.json')
    if os.path.lexists(result):
        i=result.lstat();require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_gid==os.getegid() and i.st_nlink==1 and stat.S_IMODE(i.st_mode)==0o640 and i.st_size<=4096,'resultado inseguro')
        previous=json.loads(result.read_text())
        if previous.get('status')=='running':publish(result,{'status':'review'});publish(STATE/'registry.json',{'status':'review','records':[]})
        path.unlink(missing_ok=True);return
    try:
        params=read_request(path,uid,validate_sftp);publish(result,{'status':'running'})
        ready=password_available();records=read_mixed(REGISTRY_STATE)
        if params["action"] in {"private-refresh","private-clear"}:
            from site_sftp_private_runtime import apply as private_apply
            value=private_apply(params["slug"],params["fingerprint"],params["action"],job,confirm=True)
        elif params["action"]=="recover-first":
            value=recover_first_grant(params["slug"],params["fingerprint"],confirm=True)
        elif params["action"]=="grant-password":
            require(ready,"SFTP senha ainda nao homologado")
            value=mutate_mixed(params["slug"],params["fingerprint"],"password",params["ciphertext"],job,confirm=True,require_ready=True,allow_short=True)
        elif ready or short_ready() or os.path.lexists(REGISTRY_STATE/LOGIN_STATE) or any(r["method"]=="password" for r in records):
            method="key" if params["action"]=="grant" else None
            value=mutate_mixed(params["slug"],params["fingerprint"],method,params.get("key"),job,confirm=True,allow_short=True)
        else:
            value=mutate(params["slug"],params["fingerprint"],params.get("key"),job,confirm=True)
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
