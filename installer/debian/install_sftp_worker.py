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

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm',action='store_true');a=p.parse_args()
    try:install(confirm=a.confirm)
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):sys.exit('FALHA: bootstrap SFTP recusado')
