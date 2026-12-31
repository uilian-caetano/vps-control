"""Pure, minimal identity projection for a dedicated OpenSSH daemon.

No host reads, writes or password hashes. The caller is responsible for
complete current authoritative NSS inventory, exact account manifests,
locked/unexpired site identities, and a private mount namespace. Do not
install this projection on the host /etc files.
"""
import re
from site_specs import SiteSpec
from site_sftp_login_names import allocate

NAME=re.compile(r"[a-zA-Z_][a-zA-Z0-9_.-]{0,63}\$?\Z")
def require(ok,message):
    if not ok:raise ValueError(message)

def safe_field(value):
    return type(value) is str and len(value)<=256 and all(32<=ord(ch)<=126 and ch!=":" for ch in value)

def project(sites,names,passwd,groups,locked_current,*,day):
    """Render only root, sshd and the selected site identities.

    A synthetic locked shadow is not a password source; password auth must
    continue through the independent dedicated PAM pwdfile. Site checks are
    independently required without reading any shadow hash.
    """
    require(type(passwd) is list and 1<=len(passwd)<=65536 and type(groups) is list and 1<=len(groups)<=65536,
            "inventário NSS inválido")
    require(type(day) is int and 1<=day<=100000,"data de conta inválida")
    accounts={};group_ids={}
    for row in passwd:
        require(type(row) is tuple and len(row)==7,"passwd inválido")
        name,marker,uid,gid,gecos,home,shell=row
        require(type(name) is str and NAME.fullmatch(name) and marker in ("x","!","*","!!")
                and type(uid) is int and type(gid) is int and 0<=min(uid,gid)<=max(uid,gid)<=2147483647
                and all(safe_field(v) for v in (gecos,home,shell)) and name not in accounts,"identidade NSS inválida")
        accounts[name]=row
    for row in groups:
        require(type(row) is tuple and len(row)==4,"grupo NSS inválido")
        name,marker,gid,members=row
        require(type(name) is str and NAME.fullmatch(name) and marker in ("x","!","*","!!")
                and type(gid) is int and 0<=gid<=2147483647 and gid not in group_ids and type(members) is tuple
                and len(set(members))==len(members) and all(type(x) is str and NAME.fullmatch(x) for x in members),
                "grupo NSS ambíguo")
        group_ids[gid]=row
    require(type(sites) is list and 1<=len(sites)<=100 and type(names) is dict and type(locked_current) is set,
            "inventário de sites inválido")
    # Previous map must be a generation-bound authoritative selection. Calling
    # allocation in pinned mode reproduces it exactly or refuses drift.
    require(allocate(sites,set(accounts),names)==names,"alocação divergente")
    require({"root","sshd"}<=set(accounts),"identidades internas do OpenSSH ausentes")
    root=accounts["root"];sshd=accounts["sshd"]
    require(root[2:4]==(0,0) and 100<=sshd[2]<65534 and sshd[5].startswith("/")
            and sshd[6] in ("/usr/sbin/nologin","/bin/false"),"identidade interna SSH inválida")
    selected=[root,sshd]
    selected_gids={0,sshd[3]}
    require(locked_current=={site.user for site,_,_ in sites},"estado de conta de site não comprovado")
    for site,uid,gid in sorted(sites,key=lambda x:x[0].slug):
        require(isinstance(site,SiteSpec) and site.user in accounts,"conta de site não comprovada")
        user=accounts[site.user]
        require(user[2:4]==(uid,gid) and user[5:]==("/nonexistent","/usr/sbin/nologin")
                and gid in group_ids and group_ids[gid][0]==site.user and not group_ids[gid][3]
                and not any(site.user in g[3] for g in groups),"conta ou grupo de site divergente")
        alias=names[site.slug][3]
        selected.append((alias,"x",uid,gid,"","/nonexistent","/usr/sbin/nologin"));selected_gids.add(gid)
    uids={row[2] for row in selected}
    require(len(uids)==len(selected) and all(sum(x[2]==uid for x in passwd)==1 for uid in uids)
            and selected_gids<=set(group_ids),"UID/GID projetado ambíguo")
    # root and sshd retain only exact numeric identities and shell/home;
    # no host GECOS, password marker, extra account or group is projected.
    p="".join(":".join(map(str,(r[0],"x",r[2],r[3],"",r[5],r[6])))+"\n" for r in selected)
    g="".join(f"{group_ids[gid][0]}:x:{gid}:\n" for gid in sorted(selected_gids))
    shadow="".join(f"{r[0]}:!:{day}:0:99999:7:::\n" for r in selected)
    gshadow="".join(f"{group_ids[gid][0]}:!::\n" for gid in sorted(selected_gids))
    return {"passwd":p,"group":g,"shadow":shadow,"gshadow":gshadow}

def account_current(name,status,aging):
    """Verify locked password and non-expiring account from status-only output.
    
    Caller sets LC_ALL=C; fail closed if the local shadow utility changes its
    format. No read or parsing of shadow password hashes.
    """
    require(type(name) is str and name.startswith("vps-site-") and NAME.fullmatch(name)
            and type(status) is str and len(status)<=512 and type(aging) is str and len(aging)<=4096,
            "estado de conta inconclusivo")
    fields=status.split()
    require(len(fields)==7 and fields[0]==name and fields[1]=="L","conta Unix não bloqueada")
    parsed={}
    for line in aging.splitlines():
        key,sep,value=line.partition(":")
        require(sep==":" and key.strip() and value.strip() and key.strip() not in parsed,"validade de conta inconclusiva")
        parsed[key.strip()]=value.strip()
    required={"Password expires","Password inactive","Account expires"}
    require(required<=set(parsed) and all(parsed[key]=="never" for key in required),"conta Unix expira ou exige revisão")
    return True
