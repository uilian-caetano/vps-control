"""Root-owned marker proof for the dedicated, verified nftables table.

No mutation of nftables and no automatic adoption. Callers must provide a
fixed actual nft JSON read in the same maintenance lock / network namespace.
Kernel object handles and boot identity must agree, in addition to exact
rules and address set. A marker is never created by an inventory call.
"""
import os,re,subprocess
from pathlib import Path
from site_firewall_inventory import parse,prove,listing,ENV,TABLE
from site_firewall_transaction import digest,material
from site_firewall_plan import validate
from site_hosting_transaction import directory,require,journal,sync_directory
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

def snapshot(protected,*,runner=subprocess.run,boot=current_boot,namespace=current_namespace):
    """Bounded read of the exact table plus stable boot/network namespace.

    A failed list, unexpected table schema or changed object is not absence.
    No foreign rule content is queried; no mutation or marker adoption.
    """
    validate([],protected)
    boot_id=boot();netns=namespace()
    require(type(boot_id) is str and UUID.fullmatch(boot_id) and type(netns) is int and netns>0,
            "identidade de boot/namespace inconclusiva")
    def read(*args):
        return runner(["/usr/sbin/nft","-j","-n",*args],check=True,capture_output=True,
                      text=True,timeout=10,env=ENV).stdout
    present=listing(read("list","tables"))
    if present:
        first=inspect(read("list","table","inet",TABLE),protected,boot_id,netns)
        second=inspect(read("list","table","inet",TABLE),protected,boot_id,netns)
        require(first==second,"objetos ou elementos firewall mudaram")
        value=first
    else:value=absent()
    require(listing(read("list","tables"))==present
            and boot()==boot_id and namespace()==netns,"inventário firewall mudou")
    return value

def restore_marker(path,before,after,observed,*,rollback_proved=False):
    """Restore only an exact prior marker after independently proven rollback.

    Never adopt an unknown marker, never delete a foreign resource. The only
    unlink is our root-private marker of a first transaction that was rolled
    back to proven kernel absence. Caller holds the exclusive maintenance lock.
    """
    require(os.geteuid()==0 and rollback_proved is True and observed==before,
            "rollback firewall não comprovado")
    path=Path(path);directory(path.parent,private=True)
    if owned(path,before):return True
    require(owned(path,after),"marcador firewall externo ou alterado")
    if before==absent():
        require(after["present"] is True and len(after["addresses"])==1,"rollback de criação divergente")
        path.unlink();sync_directory(path.parent)
    else:
        require(before["identity"]==after["identity"] and len(set(before["addresses"])^set(after["addresses"]))==1,
                "rollback de elementos divergente")
        journal(path,value_for(before))
    require(owned(path,before),"registro firewall não restaurado")
    return True

def bound_plan(path,protected,action,address,*,release,services,runner=subprocess.run,
               boot=current_boot,namespace=current_namespace):
    """Read-only exact plan bound to source generation and kernel identities.

    Requires independent trusted protected origins and service/release proof.
    A marker matching address values but not the live kernel handles is not
    ownership. Even a previously absent table binds this boot and namespace.
    """
    require(type(release) is str and SHA.fullmatch(release) and type(services) is str and SHA.fullmatch(services),
            "release/serviços firewall inconclusivos")
    boot_id=boot();netns=namespace()
    observed=snapshot(protected,runner=runner,boot=boot,namespace=namespace)
    require(owned(path,observed) and boot()==boot_id and namespace()==netns,
            "propriedade ou contexto firewall divergente")
    binding=digest({"release":release,"boot":boot_id,"namespace":netns,"identity":observed["identity"]})
    current={"present":observed["present"],"addresses":observed["addresses"]}
    plan=material(current,action,address,protected,ownership=observed["present"],release=binding,services=services)
    require(owned(path,observed),"marcador firewall mudou")
    return observed,plan
