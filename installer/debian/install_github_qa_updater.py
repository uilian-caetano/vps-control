"""Explicit root-only QA updater bootstrap; independent unit is not self-stopped.

No GitHub token is created or read, no SSH access is opened, no automatic
update is performed. Existing externally altered units are refused.
"""
import argparse,json,os,stat,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_hosting_transaction import create,directory,check_file,require,sync_directory
from github_qa_credential import initialize

APP=Path("/opt/vps-control-panel")
STATE=Path("/var/lib/vps-control-qa-updater")
UNIT=Path("/etc/systemd/system")
NAMES=("vps-control-qa-updater.service","vps-control-qa-updater.timer")


def run(*args):return subprocess.run(args,check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def install(*,confirm=False):
    require(confirm is True and os.geteuid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","confirmacao root/systemd obrigatoria")
    import grp
    import panel_release as release,install_panel_dev as panel
    panel.select_installed_units()
    require(release.record(APP,[panel.UNIT_DIR/name for name in panel.UNITS])==json.loads((panel.CONFIG/"release.json").read_text()),"release ativa divergente")
    directory(UNIT);directory(STATE.parent)
    plans={UNIT/name:(APP/"installer/templates"/name).read_bytes() for name in NAMES}
    for path,body in plans.items():
        if os.path.lexists(path):check_file(path,body)
    gid=grp.getgrnam("vps-control-agent").gr_gid
    if not os.path.lexists(STATE):STATE.mkdir(mode=0o750);os.chown(STATE,0,gid);STATE.chmod(0o750)
    info=STATE.lstat();require(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and info.st_gid==gid and stat.S_IMODE(info.st_mode)==0o750,"estado updater inseguro")
    initialize()
    created=[]
    try:
        for path,body in plans.items():
            if not os.path.lexists(path):create(path,body,0o644);created.append(path)
        sync_directory(UNIT);run("/usr/bin/systemctl","daemon-reload")
        run("/usr/bin/systemctl","enable","--now",NAMES[1]);run("/usr/bin/systemctl","is-active","--quiet",NAMES[1])
        for path,body in plans.items():check_file(path,body)
    except BaseException:
        if created:
            run("/usr/bin/systemctl","disable","--now",NAMES[1])
            for path in created:check_file(path,plans[path]);path.unlink()
            sync_directory(UNIT);run("/usr/bin/systemctl","daemon-reload")
        raise
    print("OK QA updater independente habilitado, nenhuma credencial configurada",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--confirm",action="store_true");args=p.parse_args()
    try:install(confirm=args.confirm)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):sys.exit("FALHA: bootstrap do updater recusado")
