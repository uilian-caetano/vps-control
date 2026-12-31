"""Private, immutable-by-tenant Redis gate; no automatic approval."""
import hashlib,os,re,json
from pathlib import Path
from site_redis_qa_smoke import REPORTS,MINIMUM,FLAGS,verify_under_locks,locked_preflight
from site_hosting_transaction import directory,require,journal
from site_hosting_tls_transaction import read_record
from site_optional_database_inventory import STATE,require_unassigned,no_public_database_ports
from site_specs import SiteSpec
from provision_site_account import manifest_path,read_manifest
from site_publication_journal import JOB
from release_compatibility import compatible_pair,root_json
from site_sftp_store import read_bytes
from site_redis_lifecycle import command
from site_optional_database_inventory import unit

READY=STATE.parent/'redis-ready.json'

def validate_report(value):
    require(isinstance(value,dict) and set(value)=={'version','status','build','flags','fixtures'}
            and type(value['version']) is int and value['version']==1 and value['status']=='done'
            and isinstance(value['build'],str) and re.fullmatch(r'[0-9]{6}',value['build']) and int(value['build'])>=MINIMUM
            and isinstance(value['flags'],dict) and set(value['flags'])==FLAGS and all(v is True for v in value['flags'].values())
            and isinstance(value['fixtures'],list) and len(value['fixtures'])==2,'relatorio Redis incompleto')
    slugs=set();domains=set()
    for f in value['fixtures']:
        require(isinstance(f,dict) and set(f)=={'slug','domain'} and isinstance(f['slug'],str) and re.fullmatch(r'rdqa[0-9a-f]{8}',f['slug'])
                and isinstance(f['domain'],str) and re.fullmatch(r'rdqa[0-9a-f]{12}\.test',f['domain'])
                and f['slug'] not in slugs and f['domain'] not in domains,'fixture Redis invalida')
        slugs.add(f['slug']);domains.add(f['domain'])
    return value

def smoke_report(job,*,reports=REPORTS):
    require(isinstance(job,str) and JOB.fullmatch(job),'relatorio Redis invalido')
    directory(reports,private=True);folder=Path(reports)/job;directory(folder,private=True)
    raw=read_bytes(folder/'report.json',0o600,8192);value=validate_report(json.loads(raw))
    for f in value['fixtures']:
        site=SiteSpec(f['slug'],f['domain'],local=True);record=read_manifest(manifest_path(site.slug))
        require(record['status']=='retired' and record['domain']==site.domain and not os.path.lexists(Path(site.root).parent),'fixture Redis ainda ativa')
        require_unassigned(site.slug)
    return value,hashlib.sha256(raw).hexdigest()

def check(*,path=READY,reports=REPORTS):
    path=Path(path)
    if not os.path.lexists(path):return False
    directory(path.parent,private=True);value=json.loads(read_bytes(path,0o600,4096))
    require(isinstance(value,dict) and set(value)=={'version','report','build','sha256'} and type(value['version']) is int and value['version']==1,'gate Redis invalido')
    report,checksum=smoke_report(value['report'],reports=reports)
    require(value['build']==report['build'] and value['sha256']==checksum,'relatorio Redis alterado')
    pair=compatible_pair(MINIMUM);require(int(report['build'])<=pair['active'],'relatorio Redis futuro')
    from site_optional_database_host_inventory import prove_stock
    prove_stock();require(no_public_database_ports(),'listener Redis inesperado')
    require(unit('redis-server.service')['LoadState']=='masked','servico Redis global nao bloqueado')
    for package in ('redis-server','redis-tools'):
        require(command('/usr/bin/dpkg-query','-W','-f=${db:Status-Status}',package).stdout.strip()=='installed','pacotes Redis ausentes')
    return True

def enable_under_locks(job,*,confirm=False,snapshot=False):
    locked_preflight(job,confirm=confirm,snapshot=snapshot)
    if os.path.lexists(READY):
        require(check(),'gate Redis anterior divergente');return {'status':'done','redis_ready':True}
    value=verify_under_locks(job,confirm=confirm,snapshot=snapshot)
    report,checksum=smoke_report(value)
    journal(READY,{'version':1,'report':value,'build':report['build'],'sha256':checksum},initial=True)
    require(check(),'gate Redis nao comprovado')
    return {'status':'done','redis_ready':True}


def verify_and_enable(job,*,confirm=False,snapshot=False):
    require(confirm is True and snapshot is True,'confirmacao Redis obrigatoria')
    from site_redis_maintenance import locked
    return locked(job,lambda _:enable_under_locks(job,confirm=True,snapshot=True),mutating=True)
