"""Strict read-only shape proof for the external SFTP admission fixture.

No nft invocation, no live writes. Only canonical exact rules qualify.
Counters are volatile; all object handles are retained in identity proof.
"""
from site_firewall_inventory import parse,canonical_row,expected_match
from site_sftp_external_plan import firewall_candidate
from site_hosting_transaction import require

TABLE="cdns_sftp_ingress_fixture"
LIVE_TABLE="vps_control_sftp_guard"

def counter(x):
    return (type(x) is dict and set(x)=={"counter"} and type(x["counter"]) is dict
            and set(x["counter"])=={"packets","bytes"}
            and all(type(n) is int and 0<=n<2**64 for n in x["counter"].values()))

def prove(raw,plan,*,timeout=None,active=True,table_name=TABLE):
    firewall_candidate(plan)  # exact canonical plan
    require(table_name in (TABLE,LIVE_TABLE),"tabela guard não reconhecida")
    require(type(active) is bool and (timeout is None and active or type(timeout) is int and 2<=timeout<=900),"prazo guard inválido")
    rows=parse(raw);require(len(rows)==6,"estrutura guard SFTP divergente")
    groups={k:[] for k in ("table","set","chain","rule")}
    for row in rows:
        key=next(iter(row));require(key in groups,"objeto guard inesperado");groups[key].append(row[key])
    require([len(groups[k]) for k in groups]==[1,1,1,3],"estrutura guard SFTP divergente")
    table=canonical_row(groups["table"][0],("family","name"))
    require(table=={"family":"inet","name":table_name},"tabela guard divergente")
    chain=canonical_row(groups["chain"][0],("family","table","name","type","hook","prio","policy"))
    require(chain=={"family":"inet","table":table_name,"name":"input","type":"filter","hook":"input","prio":-10,"policy":"accept"},"cadeia guard divergente")
    fields=("family","table","name","type")
    allowed=sorted(c.removesuffix("/32") for c in plan["clients"])
    common={"family":"inet","table":table_name,"name":"clients4","type":"ipv4_addr"}
    if timeout is None:
        values=canonical_row(groups["set"][0],fields+("elem",))
        elems=values.pop("elem")
        require(type(elems) is list and all(type(e) is str for e in elems)
                and sorted(elems)==allowed,"origens guard divergentes")
        require(values==common,"conjunto guard divergente")
    else:
        values=canonical_row(groups["set"][0],fields+("flags","timeout")+(("elem",) if active else ()))
        if active:
            elems=values.pop("elem")
            require(type(elems) is list and len(elems)==len(allowed),"origens temporárias divergentes")
            addresses=[]
            for item in elems:
                require(type(item) is dict and set(item)=={"elem"},"elemento inesperado")
                el=item["elem"]
                require(type(el) is dict and set(el)=={"val","expires"}
                        and type(el["val"]) is str and type(el["expires"]) is int
                        and 1<=el["expires"]<=timeout,"prazo de origem divergente")
                addresses.append(el["val"])
            require(sorted(addresses)==allowed,"origens temporárias divergentes")
        require(values=={**common,"flags":["timeout"],"timeout":timeout},"conjunto temporário divergente")
    dst=plan["listen"][1].removesuffix(":2222")
    port=expected_match("tcp","dport",2222)
    expected=[
        ([{"match":{"op":"==","left":{"meta":{"key":"iifname"}},"right":"lo"}},expected_match("ip","daddr","127.0.0.1"),port],{"return":None}),
        ([expected_match("ip","daddr",dst),expected_match("ip","saddr","@clients4"),port],{"return":None}),
        ([port],{"drop":None})
    ]
    handles=[groups["table"][0]["handle"],groups["set"][0]["handle"],groups["chain"][0]["handle"]]
    for row,(match,verdict) in zip(groups["rule"],expected):
        item=canonical_row(row,("family","table","chain","expr"))
        expr=item["expr"]
        require({k:v for k,v in item.items() if k!="expr"}=={"family":"inet","table":table_name,"chain":"input"}
                and type(expr) is list and len(expr)==len(match)+2
                and expr[:-2]==match and counter(expr[-2]) and expr[-1]==verdict,"regra guard divergente")
        handles.append(row["handle"])
    # Handles are unique inside their object domains, not necessarily across types.
    require(len(set(handles[3:]))==3,"regras guard duplicadas")
    return {"table":handles[0],"set":handles[1],"chain":handles[2],"rules":handles[3:],"approval":plan["approval"],"timeout":timeout,"table_name":table_name}
