"""Pure journaled host activation orchestration for a *fresh* MariaDB instance.

No real adapters, SQL mutations, systemctl commands, package installs or UI
endpoint. An independent root adapter must hold all component/site/update locks,
prove the packaged server masked/inactive, trusted data root, exact config
absence, no unknown database services and physical memory before calling this.
On failure only stop/mask the candidate service and retire exact candidate
configuration/marker; persistent database files are never removed.
"""
import hashlib,json,re
from site_optional_database_plan import MARIADB_MEMORY,admission,MariaDBPlan
from site_specs import SiteSpec
from site_mariadb_contract import host_config,service_drop_in
from site_mariadb_inventory import baseline,verify_inventory
from site_hosting_transaction import require

SHA=re.compile(r'[a-f0-9]{64}\Z')
JOB=re.compile(r'[a-f0-9]{32}\Z')
CONFIG=host_config(MariaDBPlan(SiteSpec('dbproof','dbproof.example.net')))
DROP_IN=service_drop_in()


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()


def candidate(state):
    """Immutable plan material from an independently verified bounded preflight."""
    require(type(state) is dict and set(state)=={'release','total','available','pressure','hosting_reserved','redis_sites','fresh','protected'},
            'inventario MariaDB inconclusivo')
    require(state['fresh'] is True and type(state['release']) is str and SHA.fullmatch(state['release'])
            and type(state['protected']) is str and SHA.fullmatch(state['protected']),
            'host MariaDB nao preparado ou protegido')
    capacity=admission(total=state['total'],available=state['available'],pressure=state['pressure'],
                       hosting_reserved=state['hosting_reserved'],redis_sites=state['redis_sites'],
                       mariadb_active=False,requested='mariadb')
    require(capacity['allowed'],'perfil ou memoria insuficiente para MariaDB')
    # Exclude volatile MemAvailable/pressure from digest; always rerun admission.
    return {'version':1,'action':'activate-fresh','release':state['release'],'protected':state['protected'],
            'total':state['total'],'hosting_reserved':state['hosting_reserved'],'redis_sites':state['redis_sites'],
            'memory_mib':MARIADB_MEMORY,'config_sha':hashlib.sha256(CONFIG.encode('ascii')).hexdigest(),
            'unit_sha':hashlib.sha256(DROP_IN.encode('ascii')).hexdigest()}


def activate(runtime,job,approved,*,confirmed=False,snapshot=False):
    require(confirmed is True and snapshot is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and SHA.fullmatch(approved),'confirmacao MariaDB obrigatoria')
    plan=candidate(runtime.preflight())
    require(digest(plan)==approved,'plano MariaDB mudou')
    record={'version':1,'job':job,'plan':plan,'phase':'preparing'}
    # Journal creation is exclusive, blocks previous uncertain operations.
    runtime.record(record,initial=True)
    marker=None
    def advance(phase):
        nonlocal record
        record={**record,'phase':phase}
        runtime.record(record,initial=False)
    try:
        # Adapter verifies absence, exclusive create, exact trusted permissions,
        # durable journal and config, then unmask/start only this known service.
        advance('configuring')
        require(runtime.prepare(CONFIG,DROP_IN) is True,'configuracao MariaDB nao comprovada')
        advance('starting')
        require(runtime.start_configured() is True,'MariaDB nao iniciou protegido')
        advance('proving')
        require(runtime.host_proof() is True,'host MariaDB divergente')
        schemas,accounts=runtime.objects()
        base=baseline(schemas,accounts)
        require(verify_inventory(base,[],schemas,accounts)==MARIADB_MEMORY
                and runtime.protected(plan['protected']) is True,'inventario MariaDB divergente')
        marker={'version':1,'status':'active','baseline':base}
        advance('committing')
        require(runtime.commit(marker) is True,'registro MariaDB nao gravado')
        require(runtime.reservation()==MARIADB_MEMORY+64*plan['redis_sites']
                and runtime.protected(plan['protected']) is True,'reserva MariaDB nao comprovada')
        advance('done')
        return marker
    except BaseException as failure:
        try:
            # Adapter must be idempotent for partial config/start and refuse
            # altered/unknown files or services. It may never touch DB files.
            require(runtime.stop_and_mask() is True,'MariaDB nao suspenso')
            require(runtime.remove_exact_candidate(CONFIG,DROP_IN,marker) is True,'candidato MariaDB nao retirado')
            require(runtime.clean() is True and runtime.protected(plan['protected']) is True,
                    'rollback MariaDB inconclusivo')
            advance('rolled_back')
        except BaseException as rollback:
            advance('review')
            raise RuntimeError('host MariaDB exige revisao') from rollback
        raise RuntimeError('host MariaDB recusado; dados persistentes preservados') from failure
