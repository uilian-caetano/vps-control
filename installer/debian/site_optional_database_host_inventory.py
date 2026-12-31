"""Strict read-only aggregate proof for a future shared host activation.

This is not a service lifecycle adapter. No writes or daemon operations.
An installed package/masked stock service is not an active reservation. A
managed MariaDB boundary must be complete, independently proved and charged
once; any uncertain or partial boundary refuses admission and site removal.
"""
from pathlib import Path
import os,re,subprocess
from site_hosting_transaction import require,directory
from site_optional_database_inventory import STOCK,ENV,unit,no_public_database_ports,redis_ledger,managed_reservations
from site_optional_database_plan import MARIADB_MEMORY
from site_optional_database_budget import OptionalBudget
from site_mariadb_runtime import HOST,TENANTS,VENDOR,verify_managed
from site_mariadb_contract import CONFIG,DROP_IN,SERVICE
OLD_DROP_IN=Path('/etc/systemd/system/mariadb.service.d/99-vps-control-memory.conf')

MARIADB_UNITS=('mariadb.service','mysql.service')
SOCKET_UNITS=('mariadb.socket','mysql.socket')


def inactive(row):
    return isinstance(row,dict) and row.get('LoadState') in ('not-found','masked') and row.get('ActiveState')=='inactive'


def maria_boundary(*,host=HOST,tenants=TENANTS,config=CONFIG,drop_in=DROP_IN,exists=os.path.lexists):
    require(not exists(OLD_DROP_IN),'configuração MariaDB anterior exige revisão')
    flags=[bool(exists(Path(p))) for p in (host,tenants,config,drop_in)]
    require(all(flags) or not any(flags),'limite MariaDB parcial exige revisão')
    return all(flags)


def prove_stock(*,stock_reader=unit,boundary=maria_boundary,ports=no_public_database_ports):
    managed=boundary()
    require(type(managed) is bool,'limite MariaDB inconclusivo')
    for name in STOCK:
        require(inactive(stock_reader(name)),'banco global ou socket inesperado')
    row=stock_reader(SERVICE)
    if managed:
        require(row.get('LoadState')=='loaded' and row.get('ActiveState')=='active'
                and row.get('FragmentPath')==DROP_IN and not row.get('DropInPaths'),'serviço MariaDB dedicado divergente')
    else:require(row.get('LoadState')=='not-found' and row.get('ActiveState')=='inactive','unidade MariaDB dedicada órfã')
    require(ports() is True,'listeners opcionais não comprovados')
    return managed


def combined(db,*,stock_reader,redis_proof,maria_proof,boundary=maria_boundary,ports):
    managed=prove_stock(stock_reader=stock_reader,boundary=boundary,ports=ports)
    maria=maria_proof(db) if managed else 0
    require(type(maria) is int and maria==(MARIADB_MEMORY if managed else 0),'reserva MariaDB inconclusiva')
    # The redis adapter must prove only private cache records, not reclassify
    # the independently proven MariaDB service as a global Redis process.
    redis=redis_proof(db)
    return OptionalBudget(redis,maria)


def managed_budget(db,*,boundary=maria_boundary,legacy=managed_reservations,redis_proof=redis_ledger,
                   maria_proof=verify_managed,stock_reader=unit,ports=no_public_database_ports):
    """Use complete independent ledgers for a managed MariaDB; otherwise
    preserve the established Redis-only/empty Lite proof without guessing a
    database reservation by arithmetic. Partial managed boundaries always fail.
    """
    managed=boundary()
    require(type(managed) is bool,'limite MariaDB inconclusivo')
    if not managed:
        require(prove_stock(stock_reader=stock_reader,boundary=boundary,ports=ports) is False,'fronteira MariaDB divergente')
        result=OptionalBudget(legacy(db),0)
        require(boundary() is False,'limite MariaDB mudou durante a prova')
        return result
    # Recheck boundary within the strict mixed path; never accept a missing
    # MariaDB after a positive initial observation.
    result=combined(db,stock_reader=stock_reader,redis_proof=redis_proof,
                    maria_proof=maria_proof,boundary=boundary,ports=ports)
    require(result.mariadb_active,'limite MariaDB mudou durante a prova')
    return result


def require_site_without_persistent_db(slug,*,tenants=TENANTS,boundary=maria_boundary,prove,exists=os.path.lexists):
    require(isinstance(slug,str) and re.fullmatch(r'[a-z][a-z0-9-]{1,18}[a-z0-9]',slug),'site inválido')
    managed=boundary()
    require(type(managed) is bool,'limite MariaDB inconclusivo')
    if not managed:return True
    value=prove()
    require(type(value) is int and value==MARIADB_MEMORY,'inventário MariaDB inconclusivo')
    tenants=Path(tenants);directory(tenants,private=True)
    require(not exists(tenants/(slug+'.json')),'banco persistente exige backup e retirada explícita')
    return True


def guard_site_removal(slug,*,boundary=maria_boundary,stock_reader=unit,
                       port_check=no_public_database_ports,proof=verify_managed):
    # Skip only when there is no managed MariaDB boundary. An existing,
    # partially created or unverifiable persistent DB must never be cascaded.
    managed=boundary()
    require(type(managed) is bool,'limite MariaDB inconclusivo')
    if not managed:return True
    from contextlib import closing
    import bind_site_inventory as inventory
    require(prove_stock(stock_reader=stock_reader,boundary=boundary,ports=port_check) is True,'serviço MariaDB não comprovado')
    inventory.safe_database(inventory.DATABASE)
    with closing(inventory.connect(inventory.DATABASE,True)) as db:
        db.execute('BEGIN')
        return require_site_without_persistent_db(slug,boundary=boundary,prove=lambda:proof(db))
