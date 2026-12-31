"""Pure source-scoped extension of the canonical alias projection.

The result is an inert candidate, not authorization or an activation path.
Root service/firewall/identity proofs and a coordinator remain mandatory.
"""
import hashlib
import json
from site_sftp_external_plan import firewall_candidate
from site_sftp_login_names import candidate_config, proposal as login_proposal
from site_specs import SiteSpec

def scoped_users(names, endpoint, grants):
    """Every current site keeps loopback; only selected names get /32 sources."""
    firewall_candidate(endpoint)
    if type(names) is not dict or not 1<=len(names)<=100 or type(grants) is not dict or not grants or set(grants)-set(names):
        raise ValueError("usuários externos não comprovados")
    logins=[];uids=set();gids=set()
    for slug, row in names.items():
        if type(row) is not tuple or len(row)!=4 or type(row[0]) is not str or type(row[1]) is not int or type(row[2]) is not int:
            raise ValueError("identidade inválida")
        site=SiteSpec(slug,row[0],local=True) # syntax only; actual publication eligibility is a separate proof
        login=row[3]
        if (login not in {site.user,login_proposal(site)} or login in logins
                or not (100<=row[1]<=2147483647 and 100<=row[2]<=2147483647) or row[1] in uids or row[2] in gids):
            raise ValueError("login inválido ou repetido")
        logins.append(login);uids.add(row[1]);gids.add(row[2])
    union=set();pairs=[]
    for slug,clients in sorted(grants.items()):
        if type(clients) is not list or not clients or len(clients)>16 or not all(type(a) is str and a+"/32" in endpoint["clients"] for a in clients):
            raise ValueError("origens do site inválidas")
        if len(clients)!=len(set(clients)):raise ValueError("origem duplicada")
        union.update(clients)
        pairs.extend((names[slug][3],a) for a in sorted(clients))
    if {c+"/32" for c in union}!=set(endpoint["clients"]):
        raise ValueError("firewall e escopos de site divergentes")
    return [login+"@127.0.0.1" for login in sorted(logins)]+[login+"@"+source for login,source in sorted(pairs)]

def projected_config(entries, names, endpoint, grants):
    """Only mutate two canonical global directives; keep every Match intact."""
    base=candidate_config(entries,names)
    users=scoped_users(names,endpoint,grants)
    logins=sorted(item[3] for item in names.values())
    lines=base.splitlines()
    old_allow="AllowUsers "+" ".join(logins)
    if lines.count(old_allow)!=1 or lines.count("ListenAddress 127.0.0.1")!=1:
        raise ValueError("configuração local mudou")
    if len([x for x in lines if x.startswith("ListenAddress ")])!=1:
        raise ValueError("listener adicional")
    lines[lines.index(old_allow)]="AllowUsers "+" ".join(users)
    ix=lines.index("ListenAddress 127.0.0.1")
    lines.insert(ix+1,"ListenAddress "+endpoint["listen"][1].removesuffix(":2222"))
    config="\n".join(lines)+"\n"
    normalized={slug:sorted(clients) for slug,clients in grants.items()}
    proof={"endpoint":endpoint,"names":names,"grants":normalized,"config_sha256":hashlib.sha256(config.encode("ascii")).hexdigest()}
    digest=hashlib.sha256(json.dumps(proof,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    return {"config":config,"approval":digest,"allow_users":users}
