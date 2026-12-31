"""Read-only panel backup status; never read ciphertext, key, or database.

Daily backup service already verifies a separate restored copy before exit.
Correlate a successful service invocation with a matching archive file.
Do not claim that the current archive was decrypted by this status probe.
"""
from datetime import datetime,timezone
from pathlib import Path
import os,pwd,re,stat,subprocess,time

BACKUPS=Path('/var/lib/vps-control-backups')
SERVICE='vps-control-backups.service'
TIMER='vps-control-backups.timer'
ARCHIVE=re.compile(r'panel-([0-9]{8}-[0-9]{6})-[a-f0-9]{12}\.enc\Z')
LIMIT=268435456+100000
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}

def require(condition,message):
    if not condition:raise ValueError(message)

ARCHIVE_FAILURES=frozenset(('archive-directory','archive-intermediate','archive-unknown-entry','archive-metadata','archive-time','archive-retention'))

class ArchiveReview(ValueError):
    def __init__(self,code,*,recognized=None):
        if code not in ARCHIVE_FAILURES:raise ValueError('invalid archive review code')
        self.code=code
        self.recognized=recognized
        super().__init__(code)

def archive_require(condition,code):
    if not condition:raise ArchiveReview(code)

def archives(path=BACKUPS,*,owner=None,now=None):
    owner=pwd.getpwnam('vps-control-panel').pw_uid if owner is None else owner
    now=int(time.time()) if now is None else now;path=Path(path)
    if not os.path.lexists(path):return []
    root=path.lstat()
    archive_require(stat.S_ISDIR(root.st_mode) and root.st_uid==owner and stat.S_IMODE(root.st_mode)==0o700,'archive-directory')
    entries=list(path.iterdir());archive_require(len(entries)<=32,'archive-retention')
    result=[];unknown=False
    for entry in entries:
        match=ARCHIVE.fullmatch(entry.name)
        if not match:
            # An in-progress or interrupted snapshot is not an archive.
            if re.fullmatch(r'(?:snapshot|copy)-[a-f0-9]{32}\.sqlite3(?:-journal|-wal|-shm)?|verify-[a-f0-9]{16}\.sqlite3(?:-journal|-wal|-shm)?',entry.name):
                raise ArchiveReview('archive-intermediate')
            # Do not open, stat, follow or disclose the unexpected entry.
            # Still validate every recognized daily archive, while retaining
            # the mandatory whole-inventory review flag.
            unknown=True;continue
        info=entry.lstat()
        archive_require(stat.S_ISREG(info.st_mode) and info.st_uid==owner and info.st_nlink==1
                and stat.S_IMODE(info.st_mode) in (0o400,0o600) and 0<info.st_size<=LIMIT,'archive-metadata')
        try:timestamp=int(datetime.strptime(match.group(1),'%Y%m%d-%H%M%S').replace(tzinfo=timezone.utc).timestamp())
        except (ValueError,OverflowError):raise ArchiveReview('archive-time') from None
        archive_require(0<timestamp<=now+120 and timestamp-120<=int(info.st_mtime)<=now+120,'archive-time')
        result.append({'created_at':timestamp,'mtime':int(info.st_mtime),'bytes':info.st_size})
    # Retention is seven; interrupted or unusual archive accumulation is review.
    archive_require(len(result)<=7,'archive-retention')
    rows=sorted(result,key=lambda x:(x['created_at'],x['mtime']),reverse=True)
    if unknown:raise ArchiveReview('archive-unknown-entry',recognized=rows)
    return rows

def unit(name,properties):
    require(name in (SERVICE,TIMER),'unidade de backup invalida')
    process=subprocess.run(['/usr/bin/systemctl','show',*[f'--property={p}' for p in properties],name],
                           capture_output=True,text=True,timeout=8,env=ENV)
    pairs=[line.split('=',1) for line in process.stdout.splitlines() if '=' in line]
    value=dict(pairs)
    require(len(pairs)==len(value) and set(value)<=set(properties),'estado de backup inconclusivo')
    if value.get('LoadState')=='not-found':return value
    require(process.returncode==0 and set(value)==set(properties),'estado de backup inconclusivo')
    return value

def project(rows,service,timer,*,now,mono):
    require(type(now) is int and type(mono) in (int,float) and mono>=0,'tempo de backup inconclusivo')
    require(isinstance(rows,list) and len(rows)<=7,'inventario de backup invalido')
    timer_ready=(timer.get('LoadState')=='loaded' and timer.get('ActiveState')=='active' and timer.get('UnitFileState')=='enabled')
    result={'status':'unknown','timer_ready':timer_ready,'count':len(rows),'latest_at':None,'latest_bytes':None,'last_service_at':None}
    if rows:
        result['latest_at']=rows[0]['created_at'];result['latest_bytes']=rows[0]['bytes']
    if service.get('LoadState')=='not-found' or timer.get('LoadState')=='not-found':
        result['status']='not-installed';return result
    if service.get('ActiveState') in ('activating','active','deactivating'):
        result['status']='running';return result
    if service.get('Result')!='success' or service.get('ExecMainStatus')!='0':
        result['status']='review';return result
    fields=[service.get(x) for x in ('ExecMainStartTimestampMonotonic','ExecMainExitTimestampMonotonic')]
    if not all(isinstance(x,str) and re.fullmatch(r'[0-9]{1,20}',x) for x in fields):return result
    start,finish=(int(x)/1_000_000 for x in fields)
    if not 0<start<=finish<=mono+1:return result
    begin_epoch=now-(mono-start);end_epoch=now-(mono-finish)
    result['last_service_at']=int(end_epoch)
    if not rows:return result
    latest=rows[0]
    if begin_epoch-120<=latest['created_at']<=end_epoch+120 and begin_epoch-120<=latest['mtime']<=end_epoch+120:
        result['status']='recent' if now-latest['created_at']<=30*3600 else 'stale'
    return result

def status(*,read_unit=unit,read_archives=archives,clock=time.time,monotonic=time.monotonic):
    # Report only a fixed category, never the service stderr or filenames.
    # A metadata failure must not be confused with an absent service or archive.
    empty={'status':'unknown','timer_ready':False,'count':0,'latest_at':None,'latest_bytes':None,'last_service_at':None}
    errors=(OSError,ValueError,RuntimeError,subprocess.SubprocessError,KeyError)
    service=None;timer=None
    try:service=read_unit(SERVICE,('LoadState','ActiveState','Result','ExecMainStatus','ExecMainStartTimestampMonotonic','ExecMainExitTimestampMonotonic'))
    except errors:return {**empty,'status':'service-query'}
    try:timer=read_unit(TIMER,('LoadState','ActiveState','UnitFileState'))
    except errors:return {**empty,'status':'timer-query'}
    # Avoid inspecting transient files mid-backup or absent unit.
    if service.get('ActiveState') in ('activating','active','deactivating') or 'not-found' in (service.get('LoadState'),timer.get('LoadState')):
        return project([],service,timer,now=int(clock()),mono=monotonic())
    try:rows=read_archives()
    except errors as exc:
        if isinstance(exc,ArchiveReview) and exc.code=='archive-unknown-entry' and exc.recognized is not None:
            partial=project(exc.recognized,service,timer,now=int(clock()),mono=monotonic())
            outcome=partial['status']
            return {**partial,'status':'archive-unknown-entry-'+outcome if outcome in ('recent','stale') else 'archive-unknown-entry'}
        # Preserve the independently verified timer signal but never fabricate a count.
        return {**empty,'status':exc.code if isinstance(exc,ArchiveReview) else 'archive-inventory','timer_ready':timer.get('LoadState')=='loaded' and timer.get('ActiveState')=='active' and timer.get('UnitFileState')=='enabled'}
    return project(rows,service,timer,now=int(clock()),mono=monotonic())
