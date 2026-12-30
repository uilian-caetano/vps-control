"""Actual /proc UID and start-time proof using disposable CI account only."""
import os,pwd,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_backup_quiescence import require_only_uid_process,process_start
from site_hosting_transaction import require,TransactionError
def smoke():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VPS_CONTROL_CI_DISPOSABLE')=='1'
            and os.geteuid()==0,'CI fixture required')
    user=pwd.getpwnam('vps-site-fase4a')
    require(user.pw_uid>0 and user.pw_gid>0 and user.pw_shell=='/usr/sbin/nologin','fixture identity mismatch')
    require_only_uid_process(user.pw_uid)
    children=[]
    try:
        def spawn():
            proc=subprocess.Popen(['/usr/bin/sleep','30'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,user=user.pw_uid,group=user.pw_gid,extra_groups=[],
                env={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8'})
            children.append(proc);return proc
        a=spawn();identity=(a.pid,process_start(Path('/proc')/str(a.pid)))
        require_only_uid_process(user.pw_uid,identity)
        spawn()
        try:require_only_uid_process(user.pw_uid,identity)
        except TransactionError:pass
        else:raise RuntimeError('additional simultaneous writer accepted')
    finally:
        for child in children:
            if child.poll() is None:child.terminate()
            child.wait(timeout=5)
    require_only_uid_process(user.pw_uid)
    print('OK real disposable site UID exact process start identity, second process refusal and idle proof.',flush=True)
if __name__=='__main__':smoke()
