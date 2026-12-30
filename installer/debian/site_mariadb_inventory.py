"""Pure MariaDB inventory proof, before root lifecycle integration.

All managed tenant resources are tied to immutable inventory identity.
Persistent database removal must be a separate explicitly backed-up action.
"""
import hashlib,json,re
from site_optional_database_plan import MariaDBPlan,MARIADB_MEMORY,MAX_SITES

def require(ok,message):
    if not ok:raise ValueError(message)

def tenant_record(target,identity):
    require(isinstance(identity,tuple) and len(identity)==2 and all(type(x) is int and x>0 for x in identity),'UID/GID MariaDB invalido')
    plan=MariaDBPlan(target.site)
    return {'version':1,'kind':'mariadb','status':'active','slug':target.site.slug,'site_id':target.id,
            'created_at':target.created_at,'domain':target.site.domain,'uid':identity[0],'gid':identity[1],
            'database':plan.database,'user':plan.user}

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()

def baseline(schemas,accounts):
    """Fresh server admits only known packaged local accounts and system DBs."""
    require(isinstance(schemas,list) and len(schemas)==len(set(schemas))
            and set(schemas)=={'information_schema','mysql','performance_schema','sys'},'schemas MariaDB preexistentes')
    require(isinstance(accounts,list) and all(isinstance(row,tuple) and len(row)==2 and row[1]=='localhost' for row in accounts)
            and len(accounts)==len(set(accounts)),'contas MariaDB preexistentes ou nao locais')
    require(set(accounts)=={('root','localhost'),('mysql','localhost'),('mariadb.sys','localhost')},
            'contas MariaDB fora do perfil novo')
    return {'schemas':sorted(schemas),'accounts':[list(row) for row in sorted(accounts)]}

def expected_sets(base,records):
    require(isinstance(base,dict) and set(base)=={'schemas','accounts'},'base MariaDB invalida')
    require(baseline(base['schemas'],[tuple(x) for x in base['accounts']])==base,'base MariaDB divergente')
    require(isinstance(records,list) and len(records)<=MAX_SITES,'inventario MariaDB invalido')
    schemas=set(base['schemas']);accounts={tuple(x) for x in base['accounts']};slugs=set();ids=set();uids=set()
    for row in records:
        require(isinstance(row,dict) and set(row)=={'version','kind','status','slug','site_id','created_at','domain','uid','gid','database','user'}
                and type(row['version']) is int and row['version']==1 and row['kind']=='mariadb' and row['status']=='active'
                and isinstance(row['slug'],str) and re.fullmatch(r'[a-z][a-z0-9-]{1,18}[a-z0-9]',row['slug'])
                and row['database']=='vps-'+row['slug'] and row['user']=='vps-site-'+row['slug']
                and all(type(row[k]) is int and row[k]>0 for k in ('site_id','created_at','uid','gid'))
                and isinstance(row['domain'],str) and row['slug'] not in slugs and row['site_id'] not in ids and row['uid'] not in uids,
                'registro MariaDB divergente')
        slugs.add(row['slug']);ids.add(row['site_id']);uids.add(row['uid'])
        schemas.add(row['database']);accounts.add((row['user'],'localhost'))
    return schemas,accounts

def verify_inventory(base,records,actual_schemas,actual_accounts):
    expected_schemas,expected_accounts=expected_sets(base,records)
    require(isinstance(actual_schemas,list) and len(actual_schemas)==len(set(actual_schemas)) and set(actual_schemas)==expected_schemas,'schema MariaDB orfao ou ausente')
    require(isinstance(actual_accounts,list) and len(actual_accounts)==len(set(actual_accounts)) and set(actual_accounts)==expected_accounts,'conta MariaDB orfa ou ausente')
    return MARIADB_MEMORY

def require_unassigned(slug,records):
    require(isinstance(slug,str) and re.fullmatch(r'[a-z][a-z0-9-]{1,18}[a-z0-9]',slug),'site invalido')
    require(isinstance(records,list) and all(isinstance(r,dict) and isinstance(r.get('slug'),str) for r in records),'inventario MariaDB inconclusivo')
    require(not any(r['slug']==slug for r in records),'banco persistente exige backup e retirada explicita antes da exclusao')
    return True
