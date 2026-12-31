"""Journaled narrow nftables transaction contract; no privileged adapter.

Only a future root adapter under maintenance locks may run the generated fixed
batches. Never accept arbitrary commands or flush rules. Browser confirmation,
provider snapshot/console, verified protected origins and service continuity
must be proved independently. No external or SSH rules may be changed.
"""
import hashlib,json,re
from site_firewall_plan import TABLE,canonical,validate,plan
from site_hosting_transaction import require

SHA=re.compile(r'[a-f0-9]{64}\Z')
JOB=re.compile(r'[a-f0-9]{32}\Z')

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()

def state(value,protected):
    require(type(value) is dict and set(value)=={'present','addresses'} and type(value['present']) is bool
            and type(value['addresses']) is list,'inventário de firewall inconclusivo')
    addresses=list(validate(value['addresses'],protected))
    require(addresses==value['addresses'] and (value['present'] or not addresses),'inventário de firewall divergente')
    return {'present':value['present'],'addresses':addresses}

def material(current,action,address,protected,*,ownership,release,services):
    before=state(current,protected)
    require(type(ownership) is bool and ownership==before['present']
            and type(release) is str and SHA.fullmatch(release)
            and type(services) is str and SHA.fullmatch(services),'limite firewall não comprovado')
    # Ownership marker must be independently compared to exact current
    # verified rules. Even an identical preexisting unowned table is refused.
    p=plan(before['addresses'],action,address,protected)
    result={'version':1,'before':before,'after':{'present':True,'addresses':p['after']},
            'action':action,'address':p['address'],'release':release,'services':services,
            'protected_sha':digest(sorted(set(protected)))}
    return result

def batch(before,after,protected):
    old=state(before,protected);new=state(after,protected)
    removed=set(old['addresses'])-set(new['addresses'])
    added=set(new['addresses'])-set(old['addresses'])
    if not old['present']:
        require(new['present'] and len(added)==1 and not removed,'criação firewall inválida')
        # create (not add) makes an externally created same-name table an
        # atomic error. Everything else belongs to this new table only.
        prefix='inet '+TABLE
        lines=['create table '+prefix,
               'add set '+prefix+' blocked4 { type ipv4_addr; }',
               'add set '+prefix+' blocked6 { type ipv6_addr; }',
               'add chain '+prefix+' input { type filter hook input priority -5; policy accept; }',
               'add rule '+prefix+' input ip saddr @blocked4 tcp dport { 80, 443 } counter drop',
               'add rule '+prefix+' input ip6 saddr @blocked6 tcp dport { 80, 443 } counter drop']
        address=canonical(next(iter(added)))
        name='blocked4' if address.version==4 else 'blocked6'
        lines.append('add element '+prefix+' '+name+' { '+str(address)+' }')
        return '\n'.join(lines)+'\n'
    if not new['present']:
        # Only rollback of our just-created exact one-address table may use
        # this branch; caller must independently prove full candidate.
        require(len(removed)==1 and not added,'retirada firewall inválida')
        return 'delete table inet '+TABLE+'\n'
    require(len(removed)+len(added)==1,'transição firewall inválida')
    value=next(iter(removed or added));addr=canonical(value)
    name='blocked4' if addr.version==4 else 'blocked6'
    return ('delete' if removed else 'add')+' element inet '+TABLE+' '+name+' { '+str(addr)+' }\n'

def apply(runtime,action,address,job,approved,*,confirmed=False,snapshot=False,console=False):
    require(confirmed is True and snapshot is True and console is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and SHA.fullmatch(approved),'confirmação firewall obrigatória')
    # preflight returns only fixed shape, verified origins, ownership and
    # exact release/protected service digest. All callbacks hold same locks.
    before,protected,ownership,release,services=runtime.preflight()
    candidate=material(before,action,address,protected,ownership=ownership,release=release,services=services)
    require(digest(candidate)==approved,'plano firewall mudou')
    forward=batch(candidate['before'],candidate['after'],protected)
    reverse=batch(candidate['after'],candidate['before'],protected)
    record={'version':1,'job':job,'plan':candidate,'phase':'preparing'}
    runtime.record(record,initial=True)
    def phase(value):
        nonlocal record
        record={**record,'phase':value};runtime.record(record,initial=False)
    applied=False;commit_attempted=False
    try:
        # Syntax-only check, exact state recheck, then atomic candidate.
        require(runtime.check(forward) is True,'sintaxe firewall recusada')
        require(runtime.preflight()==(before,protected,ownership,release,services),'estado firewall mudou')
        phase('applying')
        require(runtime.apply(forward) is True,'transação firewall inconclusiva')
        applied=True
        require(runtime.inventory(protected)==candidate['after'] and runtime.protected(services) is True,'prova firewall divergente')
        phase('committing')
        commit_attempted=True
        require(runtime.commit(candidate['after']) is True,'registro firewall não comprovado')
        require(runtime.ownership(candidate['after']) is True,'registro firewall divergente')
        phase('done')
        return {'status':'done','count':len(candidate['after']['addresses'])}
    except BaseException as failure:
        try:
            observed=runtime.inventory(protected)
            if applied and observed==candidate['after']:
                require(runtime.check(reverse) is True,'rollback firewall inválido')
                require(runtime.inventory(protected)==observed,'estado firewall mudou durante rollback')
                require(runtime.apply(reverse) is True,'rollback firewall inconclusivo')
            else:require(observed==candidate['before'],'firewall externo/alterado exige revisão')
            require(runtime.inventory(protected)==candidate['before'] and runtime.protected(services) is True,
                    'rollback firewall não comprovado')
            if commit_attempted:require(runtime.restore_marker(candidate['before'],candidate['after']) is True,'registro rollback divergente')
            require(runtime.ownership(candidate['before']) is True,'registro anterior divergente')
            phase('rolled_back')
        except BaseException as rollback:
            phase('review')
            raise RuntimeError('firewall exige revisão administrativa') from rollback
        raise RuntimeError('mudança firewall recusada, estado anterior comprovado') from failure
