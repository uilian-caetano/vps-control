"""Disposable proof of the production tmpfs/bind implementation.

Only the fixture startup guard and materials are substituted. The actual
runtime namespace, private tmpfs, mounts, sshd and SFTP protocol are real.
No production state, actual site, network listener or host password read.
"""
import os,sys,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,"/opt/vps-control-panel/installer/debian")
import site_sftp_alias_daemon as daemon
from site_sftp_private_namespace import SOURCES,FIXTURE,VOLATILE,namespace,inode
from site_hosting_transaction import require,directory

UNIT="vps-control-sftp.service"

def fixture_scope():
    require(os.environ.get("VPS_CONTROL_CI_DISPOSABLE")=="1" and os.geteuid()==0
            and Path("/.dockerenv").is_file() and Path("/proc/1/comm").read_text().strip()=="systemd"
            and {p.name for p in Path("/sys/class/net").iterdir()}=={"lo"}
            and Path("/proc/self/cgroup").read_text().strip()=="0::/system.slice/"+UNIT,
            "somente fixture descartável")
    return namespace()

def main():
    require(len(sys.argv)==1,"argumentos proibidos")
    with patch.object(daemon,"scope",fixture_scope):
        current=daemon.isolated()
        directory(FIXTURE,private=True);directory(VOLATILE,private=True)
        files={}
        for name,(_,mode) in SOURCES.items():
            source=FIXTURE/name;inode(source,mode);files[name]=(source.read_bytes(),mode)
        pw=VOLATILE/"passwords";inode(pw,0o600);files["passwords"]=(pw.read_bytes(),0o600)
        daemon.bind_material(current,files)
        # Only the fixture port differs from the production verifier.
        config=str(daemon.CONFIG)
        daemon.run("/usr/sbin/sshd","-t","-f",config)
        effective=daemon.run("/usr/sbin/sshd","-T","-f",config).splitlines()
        require([x for x in effective if x.startswith("listenaddress ")]==["listenaddress 127.0.0.1:2227"],
                "listener sintético divergente")
        print("OK production tmpfs and readonly bind material inside disposable namespace.",flush=True)
        os.execv("/usr/sbin/sshd",["/usr/sbin/sshd","-D","-e","-f",config])

if __name__=="__main__":main()
