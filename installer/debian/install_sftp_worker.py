"""Explicit root bootstrap for SFTP queue, only after verified QA smoke.

Creates a conditional worker/timer, never starts sshd or opens a port. The
protected registry is initially empty; the panel still requires TOTP for each
key grant/rotation/revocation. Existing unmanaged units are refused.
"""
import argparse,fcntl,grp,json,os,stat,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_hosting_transaction import create,directory,check_file,require,sync_directory
from site_sftp_store import read_bytes,read_registry
from site_sftp_lifecycle import Runtime,histories
from site_sftp_identity import STATE
from site_sftp_sshd import verify_hostkey,HOST
from site_publication_journal import JOB

APP=Path('/opt/vps-control-panel');UNIT=Path('/etc/systemd/system');RESULTS=Path('/var/lib/vps-control-sftp-worker');REPORTS=Path('/var/lib/vps-control-sftp-smoke')
NAMES=('vps-control-sftp-worker.service','vps-control-sftp-worker.timer')
FLAGS={'upload','cross_denied','wrong_key_denied','symlink_denied','shell_denied','revocation'}


def smoke_verified(root):
    root=Path(root);directory(root,private=True);done=0
    for folder in root.iterdir():
        directory(folder,private=True);require(JOB.fullmatch(folder.name),'relatorio QA invalido')
        record=json.loads(read_bytes(folder/'report.json',0o600,8192))
        require(isinstance(record,dict),'relatorio QA invalido')
        require(not os.path.lexists(folder/'fixture.sqlite3'),'fixture QA ainda presente')
        if record.get('status')=='recovered':
            require(record.get('rollback_proven') is True and record.get('fixtures_retired') is True and (folder/'recovered.sqlite3').is_file(),'recuperacao QA incompleta')
            continue
        require(record.get('status')=='done' and all(record.get(k) is True for k in FLAGS),'ensaio SFTP requer revisao')
        done+=1
    require(done>0,'ensaio SFTP nao homologado')
    return True


def ctl(*args):return subprocess.run(['/usr/bin/systemctl',*args],check=True,timeout=30,capture_output=True,text=True)


def install(*,confirm=False):
    require(confirm is True and os.geteuid()==0 and Path('/proc/1/comm').read_text().strip()=='systemd','confirme root/systemd QA')
    from activate_hosting_site import LOCK
    fd=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        i=os.fstat(fd);require(stat.S_ISREG(i.st_mode) and i.st_uid==0 and i.st_nlink==1 and not i.st_mode&0o022,'trava insegura');fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        import panel_release as release,install_panel_dev as panel
        panel.select_installed_units();require(release.record(APP,[panel.UNIT_DIR/name for name in panel.UNITS])==json.loads((panel.CONFIG/'release.json').read_text()),'release ativa divergente')
        smoke_verified(REPORTS);histories(STATE);require(read_registry(STATE)==[],'SFTP ja possui acessos');Runtime().verify([]);verify_hostkey(HOST)
        directory(UNIT);directory(RESULTS.parent);gid=grp.getgrnam('vps-control-agent').gr_gid
        plans={UNIT/name:(APP/'installer/templates'/name).read_bytes() for name in NAMES}
        for path,body in plans.items():
            if os.path.lexists(path):check_file(path,body)
            else:require(ctl('show','-p','LoadState','--value',path.name).stdout.strip()=='not-found','unidade externa')
        if not os.path.lexists(RESULTS):RESULTS.mkdir(mode=0o750);os.chown(RESULTS,0,gid);RESULTS.chmod(0o750)
        info=RESULTS.lstat();require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==gid and stat.S_IMODE(info.st_mode)==0o750,'estado worker inseguro')
        metadata=RESULTS/'registry.json';body=json.dumps({'status':'ready','records':[]},sort_keys=True).encode()
        if os.path.lexists(metadata):
            require(json.loads(read_bytes(metadata,0o640,32768))=={'status':'ready','records':[]},'metadata SFTP divergente')
            require(metadata.stat().st_gid==gid,'grupo metadata divergente')
        else:create(metadata,body,0o640);os.chown(metadata,0,gid);sync_directory(RESULTS)
        created=[]
        try:
            for path,body in plans.items():
                if not os.path.lexists(path):create(path,body,0o644);created.append(path)
            sync_directory(UNIT)
            subprocess.run(['/usr/bin/systemd-analyze','verify',*[str(p) for p in plans]],check=True,timeout=30,capture_output=True)
            ctl('daemon-reload');ctl('enable','--now',NAMES[1]);ctl('is-active','--quiet',NAMES[1]);Runtime().verify([])
            for path,body in plans.items():check_file(path,body)
        except BaseException:
            if created:
                ctl('disable','--now',NAMES[1])
                for path in created:check_file(path,plans[path]);path.unlink()
                sync_directory(UNIT);ctl('daemon-reload')
            # Metadata cannot authorize further jobs after unsuccessful bootstrap.
            if os.path.lexists(metadata) and json.loads(read_bytes(metadata,0o640,32768))=={'status':'ready','records':[]}:
                metadata.unlink();sync_directory(RESULTS)
            raise
        print('OK worker SFTP QA habilitado; nenhum daemon ou porta abertos')
    finally:os.close(fd)

def worker_uid_pair(template):
    """Exact independent migration: default system UID remains root."""
    marker=b"Type=oneshot\nGroup=vps-control-agent\n"
    require(template.count(marker)==1 and b"User=" not in template
            and b"AmbientCapabilities=" not in template,"modelo UID SFTP divergente")
    return template.replace(marker,b"Type=oneshot\nUser=root\nGroup=vps-control-agent\n",1),template


def worker_uid_plan(current,template):
    old,new=worker_uid_pair(template)
    require(current in (old,new),"unidade SFTP independente alterada")
    return old,new,current==new


def repair_uid_worker(*,confirm=False):
    """Only the exact independently installed unit, no daemon/port changes."""
    import tempfile,hashlib
    from site_sftp_external_runtime import locks,stable_local,CONTROL,LEASE,table_absent
    from site_sftp_alias_coordinator import committed
    from site_sftp_systemd import assert_idle
    from github_qa_deploy import pending_jobs
    from site_backup_active_request import require_clear
    from panel_release import tree
    require(confirm is True and os.geteuid()==os.getegid()==0
            and Path('/proc/1/comm').read_text().strip()=='systemd','confirmação root obrigatória')
    name=NAMES[0];unit=UNIT/name;timer=UNIT/NAMES[1]
    directory(UNIT)
    def replace(expected,body):
        check_file(unit,expected)
        with tempfile.NamedTemporaryFile(dir=UNIT,prefix=".sftp-worker-uid-",delete=False) as f:
            tmp=Path(f.name)
            try:
                f.write(body);os.fchown(f.fileno(),0,0);os.fchmod(f.fileno(),0o644);f.flush();os.fsync(f.fileno())
                check_file(unit,expected);os.replace(tmp,unit);sync_directory(UNIT)
            finally:tmp.unlink(missing_ok=True)
        check_file(unit,body)
    def manager(expected_user):
        props=dict(line.split("=",1) for line in ctl('show','-p','FragmentPath','-p','DropInPaths','-p','User','-p','Group','-p','ActiveState','-p','MainPID',name).stdout.splitlines())
        require(props=={'FragmentPath':str(unit),'DropInPaths':'','User':expected_user,'Group':'vps-control-agent',
                       'ActiveState':'inactive','MainPID':'0'},'unidade worker não está ociosa/canônica')
        require(ctl("is-active",NAMES[1]).stdout.strip()=="active","timer SFTP divergente")
    with locks():
        require_clear()
        require(not pending_jobs() and not os.path.lexists(CONTROL) and not os.path.lexists(LEASE) and table_absent(),
                "há operação pendente")
        active=json.loads((Path('/etc/vps-control-panel')/'release.json').read_text())
        require(tree(APP)==active["app"],"release ativa divergente")
        template=(APP/'installer/templates'/name).read_bytes()
        require(unit.lstat().st_gid==timer.lstat().st_gid==0,"grupo de unidade divergente")
        current=read_bytes(unit,0o644,16384)
        old,new,already=worker_uid_plan(current,template)
        check_file(timer,(APP/'installer/templates'/NAMES[1]).read_bytes())
        manager("" if already else "root")
        generation=committed();require(generation is not None and stable_local(generation),"SFTP local não comprovado")
        assert_idle(alias=True)
        if already:return {'status':'already','sha256':hashlib.sha256(new).hexdigest()}
        try:
            replace(old,new)
            subprocess.run(['/usr/bin/systemd-analyze','verify',str(unit)],check=True,timeout=30,capture_output=True)
            ctl('daemon-reload');manager("")
            require(not pending_jobs() and stable_local(generation) and committed()==generation,
                    "estado local mudou")
        except BaseException:
            if read_bytes(unit,0o644,16384)==new:
                replace(new,old);ctl('daemon-reload');manager('root');require(stable_local(generation),"retorno não comprovado")
            raise
        return {'status':'done','sha256':hashlib.sha256(new).hexdigest()}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm',action='store_true');p.add_argument('--repair-worker-uid',action='store_true');a=p.parse_args()
    try:
        if a.repair_worker_uid:print(json.dumps(repair_uid_worker(confirm=a.confirm),sort_keys=True))
        else:install(confirm=a.confirm)
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):sys.exit('FALHA: bootstrap SFTP recusado')
