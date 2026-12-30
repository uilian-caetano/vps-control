"""Fixed, explicitly authorized host timezone operation for managed QA.

This revision is a root adapter only. No panel/agent endpoint calls it.
The target is always America/Sao_Paulo; never set wall clock, NTP or RTC.
"""
import fcntl,hashlib,json,os,re,stat,subprocess,time
from pathlib import Path
from site_server_timezone import inspect,approval,root_file,zone_data,ZONE,ZONEINFO,TIMEZONE
from site_hosting_transaction import directory,journal,require,sync_directory
from site_hosting_tls_transaction import read_record,replace_checked
from site_python_inline_deploy import queue_guard
from site_sftp_qa_smoke import qa_boundary
from site_dependency_maintenance import service_proof
from activate_hosting_site import LOCK,STATE as HOSTING_STATE
from release_compatibility import compatible_pair,APP
from provision_site_account import state_lock
from site_publication_journal import JOB
from component_review import STATE as COMPONENT_STATE

MINIMUM=211
STATE=HOSTING_STATE/'timezone'
SHARE=Path('/usr/share/zoneinfo')
ID=re.compile(r'[a-f0-9]{64}\Z')
SERVICES=('vps-control-backups.service','vps-control-audit-prune.service')
TIMERS=('vps-control-backups.timer','vps-control-audit-prune.timer')
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}


def info():
    return subprocess.run(['/usr/bin/timedatectl','show','--property=Timezone','--value'],
                          check=True,capture_output=True,text=True,timeout=8,env=ENV).stdout.strip()

def timer_state():
    result={}
    for name in (*SERVICES,*TIMERS):
        state=subprocess.run(['/usr/bin/systemctl','show','--property=LoadState','--property=ActiveState',name],
                             check=True,capture_output=True,text=True,timeout=8,env=ENV).stdout
        pairs=[line.split('=',1) for line in state.splitlines()]
        require(len(pairs)==2,'estado de timer inconclusivo')
        values=dict(pairs)
        require(set(values)=={'LoadState','ActiveState'} and values['LoadState'] in ('loaded','not-found')
                and (values['ActiveState']=='inactive' if name in SERVICES else values['ActiveState'] in ('active','inactive')),
                'backup ou manutencao em andamento')
        result[name]=values
    return result

def raw_text():
    if not os.path.lexists(TIMEZONE):return None
    check=TIMEZONE.lstat()
    require(stat.S_ISREG(check.st_mode) and stat.S_IMODE(check.st_mode)==0o644 and check.st_nlink==1,'metadado de fuso inseguro')
    return root_file(TIMEZONE,129)

def material(pair,*,probe=inspect,clock_zone=info,services=service_proof,timers=timer_state,text=raw_text):
    current=probe();observed=clock_zone()
    require(zone_data(ZONEINFO.resolve(),observed)==zone_data(ZONEINFO.resolve(),current['current']),
            'fuso reportado por systemd diverge')
    raw=text()
    require((raw is None)==(current['text'] is None),'metadado de fuso mudou')
    value={'timezone':current,'timezone_approval':approval(current),'systemd_zone':observed,'release':pair,
           'text_sha256':None if raw is None else hashlib.sha256(raw).hexdigest(),
           'services':services(),'timers':timers()}
    return value

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()

def project(value):
    return {'current':value['timezone']['current'],'desired':ZONE,'ready':value['timezone']['ready'],'approval':digest(value)}

def reconcile_text(previous,*,read=raw_text,replace=replace_checked):
    """Update only the exact legacy /etc/timezone file if timedated left it stale."""
    now=read()
    expected=(ZONE+'\n').encode('ascii')
    if now is None:
        require(previous is None,'metadado de fuso removido')
    elif now==expected:pass
    elif previous is not None and now==previous:
        replace(TIMEZONE,previous,expected)
        require(read()==expected,'metadado de fuso nao comprovado')
    else:raise RuntimeError('metadado de fuso alterado')

def transaction(value,prior_text,path,*,write=journal,change=None,verify=inspect,clock_zone=info,services=service_proof,timers=timer_state,
                reconcile=reconcile_text,epoch=time.time,mono=time.monotonic):
    require(value['timezone']['desired']==ZONE and value['timezone']['ready'] is False,'plano de fuso invalido')
    expected_hash=None if prior_text is None else hashlib.sha256(prior_text).hexdigest()
    require(value['text_sha256']==expected_hash,'metadado de fuso mudou')
    record={'status':'preparing','plan':value}
    write(path,record,initial=True)
    try:
        beginning,elapsed=epoch(),mono()
        if change is None:
            subprocess.run(['/usr/bin/timedatectl','set-timezone',ZONE],check=True,timeout=15,env=ENV,
                           stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        else:change()
        # Prove the real localtime symlink before reconciling deprecated text.
        proof=verify(timezone=None)
        require(proof['ready'] and proof['kind']=='symlink' and clock_zone()==ZONE,'fuso nao aplicado')
        reconcile(prior_text)
        require(verify()['ready'] and clock_zone()==ZONE,'fuso final nao comprovado')
        require(abs((epoch()-beginning)-(mono()-elapsed))<=3,'relogio real mudou durante operacao')
        require(services()==value['services'] and timers()==value['timers'],'servicos ou timers alterados')
        write(path,{**record,'status':'done'})
        return {'status':'done','timezone':ZONE}
    except BaseException:
        # Do not automatically set a previous timezone or alter timers;
        # preserve exact evidence and request manual review.
        write(path,{**record,'status':'review'})
        raise

def locked(job,action,*,apply=False):
    require(os.geteuid()==0 and Path(__file__).resolve().parent==APP/'installer/debian'
            and isinstance(job,str) and JOB.fullmatch(job),'release QA instalada obrigatoria')
    qa_boundary(True,review_only=not apply)
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);account=None
    try:
        i=os.fstat(fd);require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and not i.st_mode&0o022,'trava insegura')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);account=state_lock();queue_guard(job)
        pair=compatible_pair(MINIMUM)
        if apply:require(not os.path.lexists(COMPONENT_STATE/'needs-review'),'manutencao anterior exige revisao')
        return action(pair)
    finally:
        if account is not None:os.close(account)
        os.close(fd)

def plan(job):
    return locked(job,lambda pair:project(material(pair)))

def apply(job,approved,*,confirm=False,snapshot=False):
    require(confirm is True and snapshot is True and isinstance(approved,str) and ID.fullmatch(approved),'confirmacao obrigatoria')
    def operation(pair):
        value=material(pair);require(digest(value)==approved,'plano de fuso mudou')
        if value['timezone']['ready']:return {'status':'done','timezone':ZONE}
        directory(HOSTING_STATE,private=True)
        if not os.path.lexists(STATE):STATE.mkdir(mode=0o700);sync_directory(HOSTING_STATE)
        directory(STATE,private=True)
        entries=list(STATE.iterdir());require(len(entries)<8,'historico de fuso exige revisao')
        for entry in entries:
            require(re.fullmatch(r'[a-f0-9-]{36}\.json',entry.name) and read_record(entry).get('status')=='done','fuso anterior exige revisao')
        return transaction(value,raw_text(),STATE/(job+'.json'))
    return locked(job,operation,apply=True)
