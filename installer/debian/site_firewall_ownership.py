"""Root-owned marker proof for the dedicated, verified nftables table.

No mutation of nftables and no automatic adoption. Callers must provide a
fixed actual nft JSON read in the same maintenance lock / network namespace.
Kernel object handles and boot identity must agree, in addition to exact
rules and address set. A marker is never created by an inventory call.
"""
import os,re
from pathlib import Path
from site_firewall_inventory import parse,prove
from site_firewall_transaction import digest
from site_hosting_transaction import directory,require,journal
from site_hosting_tls_transaction import read_record

UUID=re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z')
SHA=re.compile(r'[a-f0-9]{64}\Z')

def current_boot():
    value=Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
    require(UUID.fullmatch(value) is not None,'identidade de boot inconclusiva')
    return value

def current_namespace():
    value=os.stat('/proc/self/ns/net').st_ino
    require(type(value) is int and value>0,'namespace firewall inconclusivo')
    return value

def inspect(raw,protected,boot_id,namespace):
    require(type(boot_id) is str and UUID.fullmatch(boot_id) and type(namespace) is int and namespace>0,'identidade de boot/namespace inconclusiva')
    addresses=list(prove(raw,protected))
    # prove() already verified full schema, policy, handles and rule order.
    # Counters and elements deliberately excluded from stable object identity.
    handles=[]
    for row in parse(raw):
        kind=next(iter(row));entry=row[kind]
        label=entry.get('name') or entry.get('chain')
        handles.append([kind,label,entry['handle']])
    identity=digest({'boot':boot_id,'namespace':namespace,'handles':handles})
    return {'present':True,'addresses':addresses,'identity':identity}

def absent():
    return {'present':False,'addresses':[],'identity':None}

def value_for(snapshot):
    require(type(snapshot) is dict and set(snapshot)=={'present','addresses','identity'}
            and snapshot['present'] is True and type(snapshot['addresses']) is list
            and type(snapshot['identity']) is str and SHA.fullmatch(snapshot['identity']),
            'identidade firewall não comprovada')
    return {'version':1,'identity':snapshot['identity'],'addresses':snapshot['addresses']}

def owned(path,snapshot):
    path=Path(path);directory(path.parent,private=True)
    if snapshot==absent():
        return not os.path.lexists(path)
    expected=value_for(snapshot)
    if not os.path.lexists(path):return False
    return read_record(path)==expected

def commit(path,before,after,*,applied_exactly=False):
    """Commit only a caller-proved successful exact single atomic transition.

    No commands are invoked. The root adapter must independently prove the
    actual candidate after apply, protected services and exclusive locks.
    """
    require(os.geteuid()==0 and applied_exactly is True,'registro firewall exige executor root comprovado')
    path=Path(path);directory(path.parent,private=True)
    require(owned(path,before),'marcador firewall anterior divergente')
    new=value_for(after)
    if before!=absent():
        require(after['identity']==before['identity'],'identidade dos objetos firewall mudou')
        require(len(set(before['addresses'])^set(after['addresses']))==1,'alteração firewall não é individual')
    else:require(len(after['addresses'])==1,'primeiro bloqueio firewall inválido')
    journal(path,new,initial=before==absent())
    require(owned(path,after),'marcador firewall não comprovado')
    return True
