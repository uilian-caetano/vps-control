"""Explicit QA maintenance for narrowly scoped Python/PAM packages.

Read-only plan first; execution binds package inventory, release pair, SSH
policy and exact APT simulation to a reviewed digest. Requires a provider
snapshot and root confirmation; not reachable from a routine worker or
an automatic update. Never install a service on an enabled public listener.
"""
import argparse,contextlib,hashlib,json,os,re,stat,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare_host import ENV,changes
from python_dependency_plan import propose,REQUIRED
from site_hosting_transaction import require,directory,journal,create,sync_directory
from release_compatibility import compatible_pair,APP
from site_sftp_qa_smoke import qa_boundary,locked
from site_sftp_password_pam import admin_snapshot,package_proof
from github_qa_deploy import QUEUE
from site_publication_journal import JOB

MINIMUM=196
STATE=Path('/var/lib/vps-control-dependency-maintenance')
POLICY=Path('/usr/sbin/policy-rc.d')
POLICY_BODY=b'#!/bin/sh\nexit 101\n'
PACKAGES={'python':('python3-venv','gunicorn','uvicorn'),'sftp-password':('libpam-pwdfile',)}
UNITS={'python':('gunicorn.service','gunicorn.socket','uvicorn.service','uvicorn.socket'),'sftp-password':()}
APT=('/usr/bin/apt-get','--no-remove','--no-install-recommends',
     '-o','APT::Get::AllowUnauthenticated=false','-o','Acquire::AllowInsecureRepositories=false',
     '-o','Acquire::AllowDowngradeToInsecureRepositories=false',
     '-o','Acquire::Check-Valid-Until=true','-o','Dpkg::Options::=--force-confold')
APT_ENV=dict(ENV,NEEDRESTART_MODE='l')
NAME=re.compile(r'[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?\Z')
VERSION=re.compile(r'[0-9][A-Za-z0-9.+:~\-]*\Z')
DIGEST=re.compile(r'[a-f0-9]{64}\Z')
# Debian packaging may pull Python modules/wheels (not arbitrary daemons).
# python3-uvicorn requires python3-uvloop, which requires libuv1t64 on
# Debian 13. This is a new library only, not permission to upgrade libuv.
# https://packages.debian.org/trixie/amd64/python3-uvloop
def permitted_new(component,name):
    bare=name.split(':')[0]
    if component=='sftp-password':return bare=='libpam-pwdfile'
    return bare in {'gunicorn','uvicorn','python3.13-venv','python3-venv','libuv1t64'} or (
        bare.startswith('python3-') and not bare.startswith(('python3-systemd','python3-apt')))


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode('ascii')).hexdigest()


def run(*args,timeout=60):
    result=subprocess.run(args,env=ENV,check=True,text=True,capture_output=True,timeout=timeout)
    require(len(result.stdout)<=4*1024*1024,'saida manutencao excede limite')
    return result.stdout


def installed():
    require(not run('/usr/bin/dpkg','--audit').strip(),'dpkg exige revisao')
    body=run('/usr/bin/dpkg-query','-W','-f=${binary:Package}\t${db:Status-Status}\t${Version}\n')
    result={}
    for line in body.splitlines():
        fields=line.split('\t')
        require(len(fields)==3 and NAME.fullmatch(fields[0]),'inventario de pacotes invalido')
        name,status,version=fields
        if status!='installed':continue
        require(VERSION.fullmatch(version) and name not in result,'pacote instalado ambiguo')
        result[name]=version
    return result


def by_name(inventory,name):
    # APT may include architecture on names while dpkg-query omits native
    # architecture. Refuse ambiguity rather than silently match another arch.
    matching=[(n,v) for n,v in inventory.items() if n.split(':')[0]==name.split(':')[0]]
    require(len(matching)<=1,'pacote multi-arquitetura ambiguo')
    if not matching:return None
    n,v=matching[0]
    require(':' not in name or ':' not in n or name==n,'arquitetura divergente')
    return v


def simulation(component,output,before):
    require(component in PACKAGES and isinstance(output,str) and len(output)<=128*1024,'plano APT invalido')
    if component=='python':
        plan=propose(output)
        plan.pop('fingerprint')
    else:
        plan={'component':component,'upgrades':[],
              'installations':[{'name':n,'to':v} for n,v in changes(output)]}
        require({x['name'].split(':')[0] for x in plan['installations']}=={'libpam-pwdfile'},
                'plano PAM divergente')
    proposed=plan['upgrades']+plan['installations']
    require(0<len(proposed)<=80 and len({p['name'].split(':')[0] for p in proposed})==len(proposed),
            'plano APT ambiguo')
    for target in plan['installations']:
        require(permitted_new(component,target['name']) and by_name(before,target['name']) is None,
                'instalacao fora do escopo ou pacote existente: '+target['name'])
        if target['name'].split(':')[0]=='libuv1t64':
            require(any(p['name'].split(':')[0]=='python3-uvloop' for p in plan['installations']),
                    'libuv sem dependencia uvloop')
    for target in plan['upgrades']:
        require(by_name(before,target['name'])==target['from'],'versao anterior divergente')
    # Reject unexplained configuration entries or any non-Debian candidate.
    # APT still independently authenticates signed package metadata.
    names={p['name']:p['to'] for p in proposed}
    seen=set()
    for line in output.splitlines():
        if not line.startswith(('Inst ','Conf ')):continue
        fields=line.split()
        require(len(fields)>=4 and fields[1] in names,'acao APT extra')
        i=3 if fields[0]=='Inst' and fields[2].startswith('[') else 2
        require(len(fields)>i+1 and fields[i]=='('+names[fields[1]],'versao APT divergente')
        if fields[0]=='Inst':
            # Every candidate origin must describe Debian 13 stable or its
            # security/point updates. Do not accept a second foreign origin
            # for the same version, nor backports or testing.
            # APT appends an empty dependency-breakage marker to some
            # coordinated runtime upgrade rows: '(version origin [arch]) []'.
            # Accept only that exact optional empty marker; nonempty brackets,
            # other trailing text and foreign origins still fail closed.
            origin=re.fullmatch(r'(.+) \[[a-z0-9-]+\]\)(?: \[\])?', ' '.join(fields[i+1:]))
            allowed=r'Debian(?:-Security)?:13(?:\.[0-9]+)?/(?:stable|oldstable|trixie)(?:-security|-updates)?'
            require(fields[1] not in seen and origin is not None
                    and all(re.fullmatch(allowed,o.strip()) for o in origin.group(1).split(',')),
                    'origem APT fora de Debian 13')
            seen.add(fields[1])
    require(seen==set(names),'instalacoes APT incompletas')
    return plan


def exact(plan):
    return tuple(p['name']+'='+p['to'] for p in sorted(plan['upgrades']+plan['installations'],key=lambda p:p['name']))


def expected_after(before,after,plan):
    expected=dict(before)
    for target in plan['upgrades']+plan['installations']:
        # Preserve the actual dpkg architecture representation.
        found=[n for n in after if n.split(':')[0]==target['name'].split(':')[0]]
        require(len(found)==1 and by_name(after,target['name'])==target['to'],'pacote alvo divergente')
        for old in list(expected):
            if old.split(':')[0]==target['name'].split(':')[0]:del expected[old]
        expected[found[0]]=target['to']
    require(after==expected,'estado de outros pacotes alterado')
    return True


def queue_idle(job=None):
    require(job is None or (isinstance(job,str) and JOB.fullmatch(job)),"protocolo invalido")
    directory(QUEUE.parent)
    for pattern in ("*.hosting-request","*.data-request","*.component-request","*.sftp-request","*.qa-request","*.request"):
        require(not any(p.name!=str(job)+".component-request" for p in QUEUE.glob(pattern)),"fila QA ocupada")


def check_host(job=None):
    require(os.geteuid()==0 and Path(__file__).resolve().parent==APP/'installer/debian','release QA instalada obrigatoria')
    release=dict(line.split('=',1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    require(release.get('ID','').strip('"')=='debian' and release.get('VERSION_ID','').strip('"')=='13','Debian 13 obrigatorio')
    qa_boundary(True);queue_idle(job)


def unit_state(unit):
    return run('/usr/bin/systemctl','show','--value','-p','LoadState',unit).strip()


def service_proof():
    result={}
    for unit in ('ssh.service','vps-control-panel-web.service','vps-control-panel-fpm.service','vps-control-agent.socket'):
        value=run('/usr/bin/systemctl','show','--value','-p','ActiveState',unit).strip()
        require(value=='active','servico protegido indisponivel: '+unit)
        result[unit]=value
    sys.path.insert(0,str(APP/'agent/src'))
    from local_health import probe
    require(probe('https')[0]=='ok','painel local indisponivel')
    # Bind the listener set without exposing ports or process names through
    # the future panel response. No new distribution daemon may start.
    sockets=[]
    for line in run('/usr/bin/ss','-H','-ltn').splitlines():
        fields=line.split()
        require(len(fields)>=5 and fields[0]=='LISTEN','listener invalido')
        sockets.append(fields[3])
    result['listeners']=fingerprint(sorted(set(sockets)))
    return result


def simulate_readonly(*targets):
    # Never attach raw APT stdout/stderr to a panel result. Distinguish
    # simulation failure from rejection of an otherwise returned plan.
    try:return run(*APT,"-s","install",*targets)
    except subprocess.TimeoutExpired:raise RuntimeError("simulacao APT expirou") from None
    except subprocess.CalledProcessError:raise RuntimeError("simulacao APT falhou") from None
    except OSError:raise RuntimeError("simulacao APT indisponivel") from None

def root_plan(component,job=None):
    require(component in PACKAGES,'componente invalido')
    check_host(job)
    pair=compatible_pair(MINIMUM);before=installed()
    require(not os.path.lexists(POLICY),'politica de inicializacao externa exige revisao')
    require(all(by_name(before,n) is None for n in PACKAGES[component]),'instalacao parcial/existente exige revisao')
    if component=='python':
        require(all(by_name(before,n) is None for n in REQUIRED),'Python parcial exige revisao')
        code=r'require $argv[1]; $p=\VpsControl\Capacity::additions(\VpsControl\Capacity::inventory(),["python"]); exit($p["bloqueios"]?1:0);'
        try:run('/usr/bin/php8.4','-r',code,str(APP/'src/app/Capacity.php'))
        except subprocess.CalledProcessError:raise RuntimeError('capacidade Python insuficiente') from None
    units={u:unit_state(u) for u in UNITS[component]}
    require(all(v=='not-found' for v in units.values()),'unidade opcional existente')
    outcome=simulation(component,simulate_readonly(*PACKAGES[component]),before)
    require(simulation(component,simulate_readonly(*exact(outcome)),before)==outcome,
            'simulacao com versoes fixadas mudou')
    value={**outcome,'active_build':pair['active'],'rollback_build':pair['rollback'],
           'packages_before':fingerprint(before),'ssh':admin_snapshot([]),'services':service_proof(),'units':units}
    return {**value,'approval':fingerprint(value)}


@contextlib.contextmanager
def no_service_start():
    """Temporary policy only during APT; never replace an existing policy."""
    directory(POLICY.parent)
    require(not os.path.lexists(POLICY),'politica de inicializacao externa exige revisao')
    create(POLICY,POLICY_BODY,0o755)
    identity=POLICY.lstat();sync_directory(POLICY.parent)
    try:
        yield
    finally:
        current=POLICY.lstat()
        require(stat.S_ISREG(current.st_mode) and current.st_uid==0 and current.st_nlink==1
                and stat.S_IMODE(current.st_mode)==0o755 and
                (current.st_dev,current.st_ino)==(identity.st_dev,identity.st_ino)
                and POLICY.read_bytes()==POLICY_BODY,'politica de inicializacao mudou; revisao necessaria')
        POLICY.unlink();sync_directory(POLICY.parent)


def safe_public_plan(value):
    """Only package names/versions and the approval digest leave root."""
    return {k:value[k] for k in ('component','upgrades','installations','active_build','rollback_build','approval')}


def apply(component,approval,*,snapshot_confirmed=False,confirm=False,job=None,already_locked=False):
    require(confirm is True and snapshot_confirmed is True and isinstance(approval,str) and DIGEST.fullmatch(approval),
            'snapshot do provedor e confirmacao do plano obrigatorios')
    check_host(job)
    def transaction():
        value=root_plan(component,job);require(value['approval']==approval,'plano aprovado mudou')
        before=installed();require(fingerprint(before)==value['packages_before'],'inventario mudou')
        directory(STATE.parent)
        if not os.path.lexists(STATE):STATE.mkdir(mode=0o700);sync_directory(STATE.parent)
        directory(STATE,private=True)
        # A failed transaction prevents another package change until reviewed.
        from release_compatibility import root_json
        for prior in STATE.iterdir():
            directory(prior,private=True)
            require(root_json(prior/'transaction.json').get('status')=='done','manutencao anterior exige revisao')
        folder=STATE/approval;require(not os.path.lexists(folder),'plano ja executado')
        folder.mkdir(mode=0o700);directory(folder,private=True)
        marker=folder/'transaction.json'
        record={'status':'preparing','plan':value}
        journal(marker,record,initial=True)
        try:
            create(folder/'packages-before.json',(canonical(before)+'\n').encode('ascii'),0o600)
            # Reprove the real plan and version pins immediately before masking.
            require(root_plan(component,job)==value,'plano mudou antes da instalacao')
            for unit in UNITS[component]:
                directory(Path('/etc/systemd/system'))
                (Path('/etc/systemd/system')/unit).symlink_to('/dev/null')
            if UNITS[component]:
                sync_directory(Path('/etc/systemd/system'))
                run('/usr/bin/systemctl','daemon-reload')
                require(all(unit_state(u)=='masked' for u in UNITS[component]),'mascara divergente')
            queue_idle(job)
            require(simulation(component,run(*APT,'-s','install',*exact(value)),installed())==
                    {k:value[k] for k in ('component','upgrades','installations')},'plano final divergente')
            require(fingerprint(installed())==value['packages_before'],'inventario mudou antes do APT')
            record['status']='installing';journal(marker,record)
            fd=os.open(folder/'apt.log',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            try:
                with no_service_start():
                    result=subprocess.run([*APT,'-y','install',*exact(value)],env=APT_ENV,
                                          stdout=fd,stderr=subprocess.STDOUT,timeout=180 if job else 900,check=False)
                os.fsync(fd)
            finally:os.close(fd)
            require(result.returncode==0,'APT falhou; preserve snapshot')
            after=installed();expected_after(before,after,value)
            require(admin_snapshot([])==value['ssh'] and service_proof()==value['services'],'SSH ou servicos alterados')
            require(all(unit_state(u)=='masked' and os.readlink(Path('/etc/systemd/system')/u)=='/dev/null'
                        for u in UNITS[component]),'mascara nao preservada')
            if component=='sftp-password':package_proof()
            else:
                require(run('/usr/bin/python3','-c','import venv,gunicorn,uvicorn; print("ok")').strip()=='ok',
                        'runtime Python nao confirmado')
            record['status']='done';journal(marker,record)
            return {'status':'done','component':component,'approval':approval}
        except BaseException:
            record['status']='review';journal(marker,record);raise
    if already_locked:
        # Component worker owns panel/install locks for this exact request;
        # acquire account lock in the same order as other hosting operations.
        require(job is not None,'protocolo obrigatorio')
        from provision_site_account import state_lock
        account=state_lock()
        try:return transaction()
        finally:os.close(account)
    require(job is None,'protocolo requer worker')
    return locked(transaction)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('plan','apply'))
    parser.add_argument('component',choices=tuple(PACKAGES));parser.add_argument('--approval')
    parser.add_argument('--snapshot-confirmed',action='store_true');parser.add_argument('--confirm',action='store_true')
    args=parser.parse_args()
    if args.action=='plan':value=root_plan(args.component)
    else:value=apply(args.component,args.approval,snapshot_confirmed=args.snapshot_confirmed,confirm=args.confirm)
    print(canonical(value))


if __name__=='__main__':
    try:main()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
        sys.exit('FALHA: manutencao de dependencias recusada ou exige revisao; nao repetir sem verificar.')
