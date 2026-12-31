"""Explicitly authorized root-only dedicated MariaDB host adapter (QA).

Stock mariadb.service and mariadb.socket remain masked. The independent
service uses the package binary and isolated fixed socket; no dynamic vendor
environment, no alias changes, no data-directory deletion. No API endpoint.
A current AND rollback release with this boundary is required before use.
"""
import os,re,stat,subprocess,time
from pathlib import Path
from site_hosting_transaction import require,directory,journal,sync_directory
from site_mariadb_deadline import timeout as bounded_timeout,guard as budget_guard,begin_rollback
from site_hosting_tls_transaction import read_record
from site_mariadb_host_transaction import CONFIG,DROP_IN,candidate,digest,activate
from site_mariadb_activation_assets import system_assets
from site_mariadb_prepared import verify_prepared,mask_states,RECEIPT
from site_mariadb_vendor import prove_vendor
from site_mariadb_runtime import verified_host,verify_unit,_unit,all_objects,ROOT,ENV
from site_mariadb_contract import SERVICE,DROP_IN as UNIT_PATH
from site_optional_database_plan import MARIADB_MEMORY,MARIADB_SOCKET
from site_optional_database_host_inventory import maria_boundary,prove_stock
from site_optional_database_inventory import unit,no_public_database_ports
from site_dependency_maintenance import service_proof
from site_redis_maintenance import locked,pressure
from site_publication_journal import JOB
from activate_hosting_site import hosting_capacity_inventory,read_ips
from hosting_runtime import mixed_capacity,total_memory,available_memory

HISTORY=ROOT.parent/'mariadb-host-history'
WANTS=Path('/etc/systemd/system/multi-user.target.wants')/SERVICE
MINIMUM=237
SHA=re.compile(r'[a-f0-9]{64}\Z')

def stock_masks():
    return mask_states()=={'mariadb.service':'masked-inactive','mariadb.socket':'masked-inactive'}

def links():
    path=WANTS
    directory(path.parent)
    if not os.path.lexists(path):return None
    info=path.lstat()
    require(stat.S_ISLNK(info.st_mode) and info.st_uid==0 and path.resolve()==Path(UNIT_PATH),
            'vínculo de serviço MariaDB divergente')
    return {'dev':info.st_dev,'ino':info.st_ino,'target':os.readlink(path)}

def command(action):
    commands={'reload':('/usr/bin/systemctl','daemon-reload'),
              'enable':('/usr/bin/systemctl','enable',SERVICE),
              'start':('/usr/bin/systemctl','start',SERVICE),
              'stop':('/usr/bin/systemctl','stop',SERVICE),
              'verify':('/usr/bin/systemd-analyze','verify',UNIT_PATH)}
    require(action in commands,'ação MariaDB desconhecida')
    subprocess.run(commands[action],check=True,capture_output=True,text=True,timeout=bounded_timeout(30 if action in ("start","stop") else 15),env=ENV)
    return True

def read_material(pair):
    budget_guard()
    require(type(pair) is dict and pair['active']>pair['rollback']>=MINIMUM,'duas releases MariaDB compatíveis obrigatórias')
    # Capacity first, before package inspection or any path preparation.
    total=total_memory()//1024
    require(total>=1800,'perfil Lite incompatível com MariaDB')
    require(maria_boundary() is False and prove_stock() is False and links() is None
            and not os.path.lexists(Path(MARIADB_SOCKET).parent),'host MariaDB existente exige revisão')
    workers,limits,optional=hosting_capacity_inventory(read_ips())
    require(not optional.mariadb_active,'reserva MariaDB já existente')
    mixed_capacity(available_memory(),workers,limits,optional_mib=optional.total+MARIADB_MEMORY)
    require(verify_prepared() is True and stock_masks() is True,'preparo original MariaDB não comprovado')
    original=read_record(RECEIPT);vendor=prove_vendor()
    state={'release':digest({'pair':pair,'receipt':original,'vendor':vendor}),'total':total,
           'available':available_memory()//1024,'pressure':pressure(),'hosting_reserved':64*workers+sum(limits),
           'redis_sites':optional.redis_sites,'fresh':True,'protected':digest(service_proof())}
    candidate(state);budget_guard()
    return state,vendor

def history(job,*,create=False):
    directory(ROOT.parent,private=True)
    if not os.path.lexists(HISTORY):
        if not create:return None
        HISTORY.mkdir(mode=0o700);sync_directory(ROOT.parent)
    directory(HISTORY,private=True)
    entries=list(HISTORY.iterdir());require(len(entries)<16,'histórico MariaDB extenso')
    for item in entries:
        require(JOB.fullmatch(item.name),'histórico MariaDB desconhecido')
        directory(item,private=True)
        require(read_record(item/'transaction.json').get('phase') in ('done','rolled_back'),'host MariaDB anterior exige revisão')
    target=HISTORY/job
    require(not os.path.lexists(target),'pedido MariaDB repetido')
    if create:
        target.mkdir(mode=0o700);sync_directory(HISTORY)
    return target

class Runtime:
    def __init__(self,job,pair,folder):
        self.job=job;self.pair=pair;self.folder=folder
        self.assets=system_assets(job.replace('-',''),folder/'assets.json')
        self.original=None;self.vendor=None;self.link=None;self.enable_attempted=False;self.start_attempted=False
    def preflight(self):
        self.original,self.vendor=read_material(self.pair);return self.original
    def record(self,row,*,initial):
        journal(self.folder/'transaction.json',row,initial=initial)
    def prepare(self,config,unit_body):
        budget_guard()
        require((config,unit_body)==(CONFIG,DROP_IN),'plano de arquivos MariaDB divergente')
        state,vendor=read_material(self.pair)
        require(candidate(state)==candidate(self.original) and vendor==self.vendor,'plano MariaDB mudou antes do preparo')
        budget_guard()
        return self.assets.prepare(fresh_verified=True)
    def candidate_proof(self):
        return (self.assets.prove_prepared() is True and verify_prepared() is True
                and stock_masks() is True and prove_vendor(candidate=True)==self.vendor
                and self.protected(self.original['protected']) is True)
    def service_record(self,phase,*,initial=False):
        journal(self.folder/'service.json',{'phase':phase,'link':self.link},initial=initial)
    def start_configured(self):
        require(self.candidate_proof() and links() is None,'serviço MariaDB não preparado')
        require(command('verify') and command('reload') and verify_unit(_unit(),active=False),'unidade MariaDB não comprovada')
        budget_guard();self.service_record('enable-pending',initial=True);self.enable_attempted=True
        require(command('enable'),'enable MariaDB falhou')
        self.link=links();require(self.link is not None,'enable MariaDB não comprovado')
        self.service_record('start-pending')
        require(self.candidate_proof() and verify_unit(_unit(),active=False) and links()==self.link,'candidato MariaDB mudou')
        budget_guard();self.start_attempted=True;require(command('start'),'MariaDB não iniciou')
        deadline=time.monotonic()+bounded_timeout(30)
        while time.monotonic()<deadline:
            budget_guard()
            try:
                if self.host_proof() is True:
                    self.service_record('started');return True
            except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):pass
            time.sleep(.5)
        return False
    def host_proof(self):
        return stock_masks() is True and verified_host() is True and no_public_database_ports() is True
    def objects(self):return all_objects()
    def protected(self,expected):return no_public_database_ports() is True and digest(service_proof())==expected
    def commit(self,marker):
        budget_guard();proof=self.host_proof();budget_guard()
        return self.assets.commit_host(marker,proved=proof)
    def reservation(self):
        return hosting_capacity_inventory(read_ips())[2].total
    def stop_and_mask(self):
        begin_rollback()
        # Dedicated service only; stock masks never touched. If start wasn't
        # attempted, prove it wasn't independently started before cleanup.
        if not self.start_attempted:
            row=unit(SERVICE)
            require(row.get('ActiveState')=='inactive' and row.get('LoadState') in ('not-found','loaded'),
                    'unidade MariaDB inesperada')
        else:
            require(self.assets.prove_for_stop(),'ativos MariaDB mudaram')
            row=_unit()
            require(row['ActiveState'] in ('active','inactive') and verify_unit(row,active=row['ActiveState']=='active'),
                    'unidade MariaDB alterada exige revisão')
            if row['ActiveState']=='active':require(command('stop'),'MariaDB não parou')
        require(stock_masks() is True and no_public_database_ports() is True,'serviços MariaDB divergentes')
        if self.enable_attempted:
            require(self.link is not None and links()==self.link,'enable MariaDB inconclusivo')
            WANTS.unlink();sync_directory(WANTS.parent);require(links() is None,'vínculo candidato não retirado')
        else:require(links() is None,'vínculo não registrado')
        return unit(SERVICE)['ActiveState']=='inactive'
    def remove_exact_candidate(self,config,unit_body,marker):
        budget_guard()
        require((config,unit_body)==(CONFIG,DROP_IN),'rollback fora do escopo')
        if os.path.lexists(self.folder/'assets.json'):
            self.assets.rollback(service_stopped=True,expected_marker=marker)
        return command('reload') is True
    def clean(self):
        # Once a daemon changes the original datadir receipt, preserve the
        # persistent data and classify rollback as review, not fresh/prepared.
        return maria_boundary() is False and prove_stock() is False and links() is None and verify_prepared() is True

def plan(job):
    require(type(job) is str and JOB.fullmatch(job),'pedido MariaDB inválido')
    def action(pair):
        history(job);state,_=read_material(pair);value=candidate(state)
        return {'component':'mariadb','memory_mib':MARIADB_MEMORY,'socket':MARIADB_SOCKET,'approval':digest(value)}
    return locked(job,action)

def apply(job,approved,*,confirm=False,snapshot=False):
    require(confirm is True and snapshot is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and SHA.fullmatch(approved),'confirmação MariaDB obrigatória')
    def action(pair):
        history(job);state,_=read_material(pair)
        require(digest(candidate(state))==approved,'plano MariaDB mudou')
        return activate(Runtime(job,pair,history(job,create=True)),job.replace('-',''),approved,confirmed=True,snapshot=True)
    return locked(job,action,mutating=True)
