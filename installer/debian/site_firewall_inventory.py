"""Fail-closed, read-only proof of the dedicated web-block nftables table.

Never lists or projects other tables' rules, never flushes, and never changes
nftables. Schema verification must pass on disposable Debian nftables before
a privileged transaction is allowed.
"""
import json,subprocess
from site_firewall_plan import TABLE,WEB_PORTS,MAX_BLOCKS,validate
from site_hosting_transaction import require

MAX_JSON=256*1024
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}

def unique(pairs):
    value=dict(pairs)
    require(len(value)==len(pairs),'inventário firewall duplicado')
    return value

def parse(raw):
    require(type(raw) is str and 1<=len(raw.encode())<=MAX_JSON,'inventário firewall extenso ou ausente')
    value=json.loads(raw,object_pairs_hook=unique)
    require(type(value) is dict and set(value)=={'nftables'} and type(value['nftables']) is list,
            'inventário firewall inconclusivo')
    rows=value['nftables']
    require(1<=len(rows)<=1024 and all(type(row) is dict and len(row)==1 for row in rows),'inventário firewall inválido')
    require(set(rows[0])=={'metainfo'} and type(rows[0]['metainfo']) is dict
            and rows[0]['metainfo'].get('json_schema_version')==1,'schema nftables não comprovado')
    return rows[1:]

def canonical_row(value,fields):
    require(type(value) is dict and set(value)==set(fields)|{'handle'} and type(value['handle']) is int and value['handle']>0,
            'objeto firewall inesperado')
    return {k:v for k,v in value.items() if k!='handle'}

def listing(raw):
    names=set()
    for row in parse(raw):
        require(set(row)=={'table'},'listagem de tabelas inconclusiva')
        v=row['table']
        require(type(v) is dict and type(v.get('family')) is str and type(v.get('name')) is str,
                'tabela firewall não comprovada')
        name=(v['family'],v['name']);require(name not in names,'tabela firewall duplicada');names.add(name)
    return ('inet',TABLE) in names

def expected_match(protocol,field,right):
    return {'match':{'op':'==','left':{'payload':{'protocol':protocol,'field':field}},'right':right}}

def prove(raw,protected):
    """Only exact owned shape; counter values are volatile, never projected."""
    rows=parse(raw);require(len(rows)==6,'estrutura firewall divergente')
    groups={k:[] for k in ('table','set','chain','rule')}
    for row in rows:
        key=next(iter(row));require(key in groups,'objeto firewall inesperado');groups[key].append(row[key])
    require([len(groups[x]) for x in ('table','set','chain','rule')]==[1,2,1,2],'estrutura firewall divergente')
    table=canonical_row(groups['table'][0],('family','name'))
    require(table=={'family':'inet','name':TABLE},'tabela firewall divergente')
    chain=canonical_row(groups['chain'][0],('family','table','name','type','hook','prio','policy'))
    require(chain=={'family':'inet','table':TABLE,'name':'input','type':'filter','hook':'input','prio':-5,'policy':'accept'},
            'política firewall divergente')
    sets={}
    for entry in groups['set']:
        fields={'family','table','name','type'}
        if 'elem' in entry:fields.add('elem')
        value=canonical_row(entry,fields)
        name=value.get('name');require(name in ('blocked4','blocked6') and name not in sets,'conjunto firewall divergente')
        family='ipv4_addr' if name=='blocked4' else 'ipv6_addr'
        require(value.get('family')=='inet' and value.get('table')==TABLE and value.get('type')==family,'tipo firewall divergente')
        content=value.get('elem',[]);require(type(content) is list and len(content)<=MAX_BLOCKS and
              all(type(x) is str and (':' in x)==(name=='blocked6') for x in content),'elementos firewall divergentes')
        sets[name]=content
    for row,protocol,name in zip(groups['rule'],('ip','ip6'),('blocked4','blocked6')):
        value=canonical_row(row,('family','table','chain','expr'))
        require(value['family']=='inet' and value['table']==TABLE and value['chain']=='input','regra firewall divergente')
        expr=value['expr'];require(type(expr) is list and len(expr)==4,'expressão firewall divergente')
        require(expr[0]==expected_match(protocol,'saddr','@'+name)
                and expr[1]==expected_match('tcp','dport',{'set':list(WEB_PORTS)})
                and expr[3]=={'drop':None},'escopo HTTP/HTTPS firewall divergente')
        require(type(expr[2]) is dict and set(expr[2])=={'counter'} and type(expr[2]['counter']) is dict
                and set(expr[2]['counter'])=={'packets','bytes'}
                and all(type(v) is int and 0<=v<2**64 for v in expr[2]['counter'].values()),'contador firewall inválido')
    return validate(sets['blocked4']+sets['blocked6'],protected)

def read_owned(protected,*,runner=subprocess.run):
    # No arbitrary input in argv. A failed list is not proof of absence.
    command=['/usr/sbin/nft','-j','-n']
    def read(*args):
        result=runner([*command,*args],check=True,capture_output=True,text=True,timeout=10,env=ENV)
        return result.stdout
    if not listing(read('list','tables')):return {'present':False,'addresses':[]}
    values=prove(read('list','table','inet',TABLE),protected)
    return {'present':True,'addresses':list(values)}
