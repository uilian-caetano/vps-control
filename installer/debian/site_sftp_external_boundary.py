"""Read-only actual endpoint and administrative SSH baseline for a lease."""
import json,os,re,subprocess
from pathlib import Path
from site_sftp_external_transaction import digest,require
from site_sftp_external_plan import firewall_candidate
from site_sftp_password_pam import admin_snapshot
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}

def run(*args):
    return subprocess.run(args,check=True,timeout=10,capture_output=True,text=True,env=ENV).stdout

def network(plan,addresses,routes):
    firewall_candidate(plan)
    target=plan["listen"][1].removesuffix(":2222")
    require(type(addresses) is list and len(addresses)<=64,"interfaces inconclusivas")
    matches=[]
    for interface in addresses:
        require(type(interface) is dict and type(interface.get("ifname")) is str and type(interface.get("addr_info")) is list,"interface inválida")
        for addr in interface["addr_info"]:
            if addr.get("local")==target:
                require(addr.get("family")=="inet" and addr.get("scope")=="global" and "UP" in interface.get("flags",[])
                        and re.fullmatch(r"[A-Za-z0-9_.-]{1,15}",interface["ifname"]),"endereço externo indisponível")
                matches.append({"dev":interface["ifname"],"index":interface["ifindex"],"address":target,"prefix":addr["prefixlen"]})
    require(len(matches)==1 and type(matches[0]["index"]) is int and matches[0]["index"]>0
            and type(matches[0]["prefix"]) is int and 1<=matches[0]["prefix"]<=32,"endereço externo não exclusivo")
    dev=matches[0]["dev"];origins=[]
    require(type(routes) is dict and set(routes)=={c.removesuffix("/32") for c in plan["clients"]},"rota de origem não comprovada")
    for source,rows in sorted(routes.items()):
        require(type(rows) is list and len(rows)==1,"rota de origem ambígua")
        r=rows[0]
        require(type(r) is dict and r.get("dst")==source and r.get("dev")==dev
                and r.get("from",r.get("prefsrc"))==target and r.get("type","unicast")=="unicast","rota de origem divergente")
        origins.append({"source":source,"dev":dev,"from":target,"gateway":r.get("gateway")})
    return {"interface":matches[0],"origins":origins}

def admin_listener(raw,pid):
    require(type(pid) is int and pid>1,"PID SSH administrativo inválido")
    result=[]
    for line in raw.splitlines():
        row=line.split(None,5)
        require(len(row)==6 and row[0]=="LISTEN" and row[3].endswith(":22")
                and str(pid) in re.findall(r"\bpid=(\d+)",row[5]),"listener SSH administrativo não comprovado")
        # systemd socket activation may retain PID1; no unrelated daemon.
        require(set(re.findall(r"\bpid=(\d+)",row[5]))<={str(pid),"1"},"listener administrativo compartilhado")
        result.append(row[3])
    require(bool(result) and len(result)==len(set(result)),"listener administrativo inconclusivo")
    return sorted(result)

def stable_host(plan):
    """No secret material; exact admin service identity and route only."""
    require(os.geteuid()==0,"requer root")
    def admin():
        unit=run("/usr/bin/systemctl","show","ssh.service","-p","ActiveState","-p","MainPID","-p","FragmentPath","-p","DropInPaths")
        pairs=[s.split("=",1) for s in unit.splitlines()]
        require(all(len(p)==2 for p in pairs) and len(pairs)==4,"unidade SSH inconclusiva")
        props=dict(pairs)
        require(set(props)=={"ActiveState","MainPID","FragmentPath","DropInPaths"} and props["ActiveState"]=="active"
                and props["MainPID"].isdigit() and int(props["MainPID"])>1
                and props["FragmentPath"] in ("/usr/lib/systemd/system/ssh.service","/lib/systemd/system/ssh.service"),
                "unidade administrativa divergente")
        pid=int(props["MainPID"])
        require(Path("/proc",str(pid),"exe").resolve()==Path("/usr/sbin/sshd").resolve()
                and Path("/proc",str(pid)).stat().st_uid==0,"processo administrativo divergente")
        return {"unit":props,"listen":admin_listener(run("/usr/bin/ss","-H","-ltnp","sport = :22"),pid)}
    server=plan["listen"][1].removesuffix(":2222")
    def endpoint():return network(plan,json.loads(run("/usr/sbin/ip","-j","-4","address","show")),
                                  {source:json.loads(run("/usr/sbin/ip","-j","-4","route","get",source,"from",server)) for source in [c.removesuffix("/32") for c in plan["clients"]]})
    a=admin();n=endpoint()
    require(admin()==a and endpoint()==n,"baseline mudou")
    return {"admin":a,"network":n}

def protection(plan,selected):
    host=stable_host(plan)
    admin=admin_snapshot([r["user"] for r in selected["records"]])
    require(stable_host(plan)==host,"baseline mudou durante prova")
    return digest({"host":host,"ssh_policy":admin}),host
