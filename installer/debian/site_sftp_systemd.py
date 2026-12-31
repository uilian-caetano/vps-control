"""Fixed-path systemd adapters for the independent QA loopback SFTP service.

No calls on import. A root lifecycle transaction must hold maintenance and
account locks, validate configuration/identities and stop the daemon before
changing mounts. Administrative SSH and firewall are never touched here.
"""
import os,re,subprocess,time
from pathlib import Path
from site_specs import SiteSpec
from site_sftp_plan import ROOT,mount_unit
from site_sftp_registry import SERVICE,validate
from site_sftp_mount import root_create,root_dir,mountinfo,mount_record
from site_sftp_identity import check_mount
from site_hosting_transaction import require,directory,sync_directory,check_file

UNIT_ROOT=Path('/etc/systemd/system')
CHROOT=Path(ROOT)
CGROUP=Path('/sys/fs/cgroup/system.slice/vps-control-sftp.service')
ADDRESS='127.0.0.1:2222'
EXE=Path('/usr/sbin/sshd')


def run(*args,check=True):
    return subprocess.run(args,check=check,timeout=25,capture_output=True,text=True,env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'})


def ctl(*args,check=True):return run('/usr/bin/systemctl',*args,check=check)


def require_root():
    require(os.geteuid()==0 and Path('/proc/1/comm').read_text().strip()=='systemd','root/systemd obrigatorio')


def checked_records(records):
    # Legacy key-only lifecycle remains compatible. Mixed entries are already
    # normalized and must all satisfy the stricter v2 contract.
    if isinstance(records,list) and any(isinstance(r,dict) and "method" in r for r in records):
        from site_sftp_mixed_inventory import validate as mixed_validate
        return mixed_validate(records)
    return validate(records)


def sites(records):
    return [SiteSpec(r['slug'],r['domain'],local=r['local']) for r in checked_records(records)]


def listener_lines(output):
    return [line.split(None,5) for line in output.splitlines() if line.strip()]


def verify_listener(output,pid):
    rows=listener_lines(output);require(type(pid) is int and pid>1 and len(rows)==1,'listener SFTP divergente')
    row=rows[0];require(len(row)==6 and row[0]=='LISTEN' and row[3]==ADDRESS and re.search(r'\bpid='+str(pid)+r'(?:,|\))',row[5]),'listener SFTP nao e o daemon dedicado')
    require(set(re.findall(r'\bpid=(\d+)',row[5]))=={str(pid)},'listener SFTP compartilhado')
    return True


def no_connections(output):
    require(not output.strip(),'sessao SFTP ativa; desconecte antes de alterar')
    return True


def parse_pids(output,pid):
    require(type(pid) is int and pid>1,'PID SFTP invalido')
    parts=output.split();require(all(re.fullmatch(r'[1-9][0-9]*',p) for p in parts),'cgroup SFTP invalido')
    require(set(map(int,parts))=={pid},'sessao SFTP ativa; desconecte antes de alterar')
    return True


def listeners():return run('/usr/bin/ss','-H','-ltnp','sport = :2222').stdout


def state(unit):
    result=ctl('is-active',unit,check=False);status=result.stdout.strip();require(status in {'active','inactive','failed','unknown','activating','deactivating'},'estado systemd inconclusivo')
    return status


def active(unit):return state(unit)=='active'


def property_value(name,unit=SERVICE):return ctl('show',unit,'-p',name,'--value').stdout.strip()


def verify_mount_unit(site):
    name,body=mount_unit(site);target=CHROOT/site.user/'public'
    require(property_value('FragmentPath',name)==str(UNIT_ROOT/name) and not property_value('DropInPaths',name),'unidade mount nao gerenciada')
    check_file(UNIT_ROOT/name,body.encode('ascii'))
    require(property_value('Where',name)==str(target),'destino mount divergente')
    observed=state(name)
    # systemd replaces What with the backing block device after a bind
    # becomes active. Prove the actual mount's device/inode and flags,
    # rather than accepting either an arbitrary source or a device name.
    if observed=='active':check_mount(site)
    else:
        require(observed in {'inactive','unknown'} and property_value('What',name)==site.root,'origem mount divergente')
    return name


def fallback_listener(output,tcp):
    """Kernel socket cgroup proof when ptrace-restricted /proc/<pid>/exe is unreadable."""
    rows=listener_lines(output)
    require(len(rows)==1 and len(rows[0])==6 and rows[0][0]=="LISTEN" and rows[0][3]==ADDRESS,
            "listener SFTP divergente")
    details=rows[0][5].split()
    inodes=[x[4:] for x in details if x.startswith("ino:")]
    require(len(inodes)==1 and re.fullmatch(r"[1-9][0-9]*",inodes[0])
            and [x for x in details if x.startswith("cgroup:")]==["cgroup:/system.slice/"+SERVICE],
            "cgroup socket SFTP divergente")
    # Match the kernel's precise listening IPv4 address and inode, root UID.
    candidates=[]
    for line in tcp.splitlines()[1:]:
        fields=line.split()
        if len(fields)>=10 and fields[1]=="0100007F:08AE" and fields[3]=="0A":
            candidates.append(fields)
    require(len(candidates)==1 and candidates[0][2]=="00000000:0000" and candidates[0][7]=="0"
            and candidates[0][9]==inodes[0],"socket SFTP sem dono root comprovado")
    return True


def restricted_process(pid):
    # Only a root-owned systemd main process, not an arbitrary process name.
    root=Path("/proc")/str(pid);info=root.stat()
    require(info.st_uid==0 and info.st_gid==0 and root.joinpath("comm").read_text().strip()=="sshd",
            "processo SFTP nao pertence a root")
    status=dict(line.split(":",1) for line in root.joinpath("status").read_text().splitlines() if ":" in line)
    require(status.get("Uid","").split()==["0"]*4 and status.get("Gid","").split()==["0"]*4
            and root.joinpath("cgroup").read_text().strip()=="0::/system.slice/"+SERVICE,
            "identidade ou cgroup do processo SFTP divergente")
    raw=root.joinpath("stat").read_text();fields=raw[raw.rfind(")")+2:].split()
    require(len(fields)>19 and fields[19].isdigit(),"inicio do processo SFTP inconclusivo")
    return fields[19]


def manager_start(value,pid,*,alias=False,exec_main_pid=None):
    if alias:
        from site_sftp_alias_unit import COMMAND
        prefix="{ path=/usr/bin/python3 ; argv[]="+COMMAND+" ; ignore_errors=no ; "
    else:prefix="{ path=/usr/sbin/sshd ; argv[]=/usr/sbin/sshd -D -e -f /etc/vps-control-sftp/sshd_config ; ignore_errors=no ; "
    # Debian 13 systemd 257 may retain a running MainPID and ExecMainPID
    # after daemon-reload while resetting the ExecStart execution record
    # to its exact unexecuted metadata. Accept that representation only
    # when a caller independently proved both manager PIDs are identical.
    # The canonical executable/argv and additional cgroup, UID, kernel
    # socket and process-start proof remain mandatory in the caller.
    reset="start_time=[n/a] ; stop_time=[n/a] ; pid=0 ; code=(null) ; status=0/0 }"
    require(type(pid) is int and pid>1
            and value.startswith(prefix) and value.count("path=")==1 and value.count("argv[]=")==1
            and (re.search(r"(?:^| ; )pid="+str(pid)+r" ; code=",value) is not None
                 or (type(exec_main_pid) is int and exec_main_pid==pid and value==prefix+reset)),
            "comando SFTP systemd divergente")
    return True


def verify_service_identity(*,alias=False):
    require(property_value('FragmentPath')==str(UNIT_ROOT/SERVICE) and not property_value('DropInPaths'),'unidade SFTP nao gerenciada')
    require(property_value('ControlGroup')=='/system.slice/'+SERVICE,'cgroup SFTP divergente')
    value=property_value('MainPID');require(value.isdigit() and int(value)>1,'PID SFTP invalido');pid=int(value)
    if alias:
        require(property_value('ExecMainPID')==str(pid),'processo SFTP systemd divergente')
        manager_start(property_value('ExecStart'),pid,alias=True,exec_main_pid=pid)
    try:executable=os.readlink(Path('/proc')/str(pid)/'exe')
    except PermissionError:
        # The worker deliberately lacks CAP_SYS_PTRACE. Linux suppresses
        # /proc/<pid>/exe and ss -p for a privileged daemon. Never expand
        # worker capabilities: prove exact systemd identity + kernel socket
        # cgroup/inode/UID with before/after PID/start-time verification.
        require(property_value('ExecMainPID')==str(pid) and property_value('User') in ('','root')
                and property_value('Group') in ('','root'),'processo SFTP systemd divergente')
        manager_start(property_value('ExecStart'),pid,alias=alias,exec_main_pid=pid)
        before=restricted_process(pid)
        fallback_listener(run('/usr/bin/ss','-H','-ltnpe','sport = :2222').stdout,Path('/proc/net/tcp').read_text())
        require(property_value('MainPID')==str(pid) and property_value('ExecMainPID')==str(pid)
                and restricted_process(pid)==before,'processo SFTP mudou durante verificacao')
    else:
        require(Path(executable)==EXE.resolve(),'processo SFTP divergente')
        verify_listener(listeners(),pid)
        if alias:require(property_value('MainPID')==str(pid) and property_value('ExecMainPID')==str(pid),'processo SFTP mudou durante verificacao')
    return pid


def assert_idle(*,alias=False):
    pid=verify_service_identity(alias=alias);require(CGROUP.is_dir(),'cgroup SFTP ausente')
    require(not any(path.is_dir() for path in CGROUP.iterdir()),'subgrupo SFTP inesperado')
    parse_pids((CGROUP/'cgroup.procs').read_text(),pid)
    no_connections(run('/usr/bin/ss','-H','-tn','state','established','sport = :2222').stdout)


def require_stopped():
    require(state(SERVICE) in {'inactive','unknown'} and not listeners().strip(),'daemon SFTP ou porta ainda ativos')
    return True


def stopped_service(records,*,disable=False,alias=False):
    require_root();records=checked_records(records)
    if records:
        require(active(SERVICE),'servico SFTP anterior ausente');assert_idle(alias=alias)
        # Disable before removing the exact managed unit on last revocation.
        if disable:ctl('disable',SERVICE)
        ctl('stop',SERVICE)
    return require_stopped()


def ensure_new_chroot(site):
    require_root();require(isinstance(site,SiteSpec),'site invalido');directory(CHROOT.parent);root_create(CHROOT,exist_ok=True)
    require(CHROOT.resolve()==CHROOT,'chroot nao canonico')
    chroot=CHROOT/site.user;require(not os.path.lexists(chroot),'chroot preexistente; revisao necessaria');root_create(chroot)
    target=chroot/'public';root_create(target);sync_directory(chroot);sync_directory(CHROOT)
    require(mount_record(mountinfo(),target) is None,'mount ja presente')
    return True


def start_mount(site):
    require_root();name,_=mount_unit(site);root_dir(CHROOT);root_dir(CHROOT/site.user);target=CHROOT/site.user/'public'
    root_dir(target);require(mount_record(mountinfo(),target) is None,'mount inesperado')
    verify_mount_unit(site);ctl('start',name);require(active(name),'mount nao ativo');return check_mount(site)


def stop_mount(site,expected):
    require_root();name,_=mount_unit(site);target=CHROOT/site.user/'public'
    verify_mount_unit(site);require(check_mount(site)==expected and active(name),'mount divergente antes de parar')
    ctl('stop',name);require(state(name) in {'inactive','unknown'} and mount_record(mountinfo(),target) is None,'mount nao desmontado')
    root_dir(target);require(not any(target.iterdir()),'chroot contem arquivos inesperados')
    return True


def remove_empty_chroot(site):
    require_root();chroot=CHROOT/site.user;target=chroot/'public'
    require(mount_record(mountinfo(),target) is None,'mount ainda ativo');root_dir(chroot);root_dir(target)
    if os.path.lexists(chroot/'private'):
        # This site is already being revoked and its public mount is gone.
        # Remove only the independently verified derived snapshots, never
        # application files, live database or log source.
        from site_sftp_identity import live_identity
        from site_sftp_private_projection import read_sealed,remove_sealed
        from site_removal_quarantine import no_nested_mounts
        actual,uid,gid=live_identity(site.slug);require(actual==site,'identidade privada divergente')
        no_nested_mounts(chroot/'private',mountinfo())
        snapshot=read_sealed(chroot/'private',site=site.slug,uid=uid,gid=gid)
        require(remove_sealed(chroot/'private',snapshot,guard=lambda:mount_record(mountinfo(),target) is None),
                'projeção privada não removida')
    require(not any(target.iterdir()) and {p.name for p in chroot.iterdir()}=={'public'},'chroot nao vazio')
    target.rmdir();chroot.rmdir();sync_directory(CHROOT)


def reload():require_root();ctl('daemon-reload')


def verify_runtime(records,*,alias=False):
    require_root();records=checked_records(records)
    if not records:return require_stopped()
    require(active(SERVICE) and ctl('is-enabled',SERVICE).stdout.strip()=='enabled','servico SFTP inativo ou nao persistente');verify_service_identity(alias=alias)
    for site in sites(records):
        require(active(verify_mount_unit(site)),'mount SFTP inativo');check_mount(site)
    return True


def start_service(records,*,alias=False):
    require_root();records=checked_records(records);require(bool(records),'inventario vazio');require_stopped()
    if any('method' in r for r in records):
        from site_sftp_mixed_sshd import verify_live
    else:
        from site_sftp_sshd import verify_live
    verify_live(records)
    for site in sites(records):
        require(active(verify_mount_unit(site)),'mount SFTP ausente');check_mount(site)
    ctl('enable','--now',SERVICE)
    if not alias:return verify_runtime(records)
    # Type=simple is active while the wrapper is still proving files and
    # MountNamespace. Wait for the actual sshd/listener; never accept a PID
    # of the wrapper as success. Bounded and fail closed on service failure.
    deadline=time.monotonic()+20
    while True:
        try:return verify_runtime(records,alias=True)
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
            require(time.monotonic()<deadline and state(SERVICE) in ('active','activating'),
                    'daemon SFTP isolado não iniciou')
            time.sleep(.2)
