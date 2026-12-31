"""Root-only, time-bounded QA SFTP lease. No password or arbitrary command argument."""
import argparse,json,os,signal,subprocess,sys,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_sftp_external_runtime import Runtime,locks,CONTROL,LEASE,LAST,table_absent,candidate
from site_sftp_external_marker_io import read,now_ns,unique
from site_sftp_external_transaction import require,digest,enable,revoke,JOB,SHA
from site_sftp_external_plan import proposal
from site_sftp_external_recovery import recover,load
from site_sftp_external_receipt import verify as verify_external
from site_sftp_alias_assets import read_names

UNIT="vps-control-sftp-external-lease.service"
SCRIPT="/opt/vps-control-panel/installer/debian/site_sftp_external_cli.py"
PYTHON="/usr/bin/python3"
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}

def root():
    require(os.geteuid()==0 and os.getegid()==0 and Path("/proc/1/comm").read_text().strip()=="systemd","root:root/systemd obrigatório")

def unit_scope():
    root()
    require(Path("/proc/self/cgroup").read_text().strip()=="0::/system.slice/"+UNIT,"unidade de lease exclusiva obrigatória")
    output=subprocess.run(["/usr/bin/systemctl","show",UNIT,"-p","Transient","-p","FragmentPath","-p","DropInPaths"],check=True,timeout=5,capture_output=True,text=True,env=ENV).stdout
    require(dict(line.split("=",1) for line in output.splitlines())=={"Transient":"yes","FragmentPath":"/run/systemd/transient/"+UNIT,"DropInPaths":""},"unidade transitória divergente")

def spec(args):
    # proposal validates exact IPv4 syntax; runtime independently verifies
    # actual address ownership, route, committed account and protected SSH.
    p=proposal(enabled=True,address=args.address,observed_addresses=[args.address],clients=[args.client])
    return p,{args.slug:[args.client]}

def plan(args):
    root()
    p,g=spec(args)
    with locks() as ids:
        require(not os.path.lexists(CONTROL) and not os.path.lexists(LEASE) and table_absent(),"lease anterior exige revisão")
        runtime=Runtime(p,g,args.seconds,"0"*32,ids)
        m=runtime.preflight();names=read_names(runtime.selected["names"],runtime.selected["records"])
        require(args.slug in names,"conta não registrada")
        return {"status":"plan","approval":digest(m),"address":args.address,"port":2222,"client":args.client,
                "slug":args.slug,"login":names[args.slug][3],"seconds":args.seconds}

def command(args,job):
    require(type(job) is str and JOB.fullmatch(job) and type(args.approval) is str and SHA.fullmatch(args.approval)
            and args.confirm is args.snapshot is args.console is True and type(args.seconds) is int and 60<=args.seconds<=600,
            "confirmação exata/snapshot/console obrigatórios")
    spec(args)
    stop=" ".join([PYTHON,"-I","-B",SCRIPT,"recover",job])
    return ["/usr/bin/systemd-run","--unit="+UNIT,"--collect","--no-block","--property=Type=exec",
            "--property=User=root","--property=Group=root","--property=Restart=no","--property=UMask=0077",
            "--property=RuntimeMaxSec="+str(args.seconds+90),"--property=TimeoutStopSec=60",
            "--property=ExecStopPost="+stop,PYTHON,"-I","-B",SCRIPT,"run",args.slug,args.address,args.client,
            str(args.seconds),args.approval,job,"--confirm","--snapshot","--console"]

def launch(args):
    root()
    require(args.confirm is args.snapshot is args.console is True,"confirmação/snapshot/console obrigatórios")
    require(plan(args)["approval"]==args.approval,"plano aprovado mudou")
    job=uuid.uuid4().hex
    subprocess.run(command(args,job),check=True,timeout=10,capture_output=True,text=True,env=ENV)
    return {"status":"starting","job":job}

def hold(runtime,approval,job,*,confirmed,snapshot,console):
    """Both FLOCKs are held by caller for the entire lease."""
    stopped=False
    def stop(signum,frame):
        nonlocal stopped
        stopped=True
    old=signal.signal(signal.SIGTERM,stop)
    previous=signal.signal(signal.SIGINT,stop)
    active=None
    try:
        result=enable(runtime,job,approval,confirmed=confirmed,snapshot=snapshot,console=console)
        active={"version":1,"job":job,"plan":runtime.plan,"phase":"done","guard":runtime.g}
        require(result["status"]=="done","lease não comprovada")
        # Kernel starts its expiry before marker issuance. Close promptly on
        # signal or at most marker deadline; guard remains authoritative.
        deadline=runtime.envelope["marker"]["expires_ns"]-2_000_000_000
        print("OK lease SFTP temporária ativa; fechamento automático programado.",flush=True)
        while not stopped and now_ns()<deadline:
            time.sleep(min(.5,max(.01,(deadline-now_ns())/1_000_000_000)))
    finally:
        try:
            if active is not None:
                require(revoke(runtime,active)=={"status":"closed"} and runtime.finish(),"retorno local não comprovado")
                print("OK lease SFTP encerrada; listener local comprovado.",flush=True)
        finally:
            signal.signal(signal.SIGTERM,old);signal.signal(signal.SIGINT,previous)
    return {"status":"closed","job":job}

def run(args):
    unit_scope()
    p,g=spec(args)
    with locks() as ids:
        require(not os.path.lexists(CONTROL) and not os.path.lexists(LEASE) and table_absent(),"lease anterior exige revisão")
        runtime=Runtime(p,g,args.seconds,args.job,ids)
        return hold(runtime,args.approval,args.job,confirmed=args.confirm,snapshot=args.snapshot,console=args.console)

def status(job):
    root()
    require(type(job) is str and JOB.fullmatch(job),"job inválido")
    if not os.path.lexists(CONTROL):
        require(not os.path.lexists(LEASE) and table_absent(),"estado externo incerto")
        if not os.path.lexists(LAST):return {"status":"absent","job":job}
        from site_sftp_store import read_bytes
        last=json.loads(read_bytes(LAST,0o600,65536),object_pairs_hook=unique)
        row=last["row"]
        if row["job"]!=job:return {"status":"absent","job":job}
        require(row["phase"] in ("closed","rolled_back"),"recibo de fechamento incerto")
        from site_sftp_alias_coordinator import committed
        from site_sftp_external_runtime import stable_local
        require(stable_local(committed()),"listener local não comprovado")
        return {"status":row["phase"],"job":job}
    value=load(job);row=value["row"]
    # A terminal journal is not the final receipt. Until finish() (or the
    # independent recovery unit) removes CONTROL and proves the local baseline,
    # callers must not treat the lease as closed.
    if row["phase"] in ("closed","rolled_back"):return {"status":"closing","job":job}
    if row["phase"]!="done":return {"status":row["phase"],"job":job}
    envelope=read();m=row["plan"]
    if envelope is None or now_ns()>=envelope["marker"]["expires_ns"]-2_000_000_000:return {"status":"closing","job":job}
    computed,selected,ext,host=candidate(m["endpoint"],value["grants"],m["seconds"])
    require(computed==m and host==value["host"] and envelope["grants"]==value["grants"],"baseline externo mudou")
    r=Runtime(m["endpoint"],value["grants"],m["seconds"],job,[])
    r.plan=m;r.selected=selected;r.ext=ext;r.envelope=envelope;r.g=row["guard"];r.host=host
    owner=verify_external(selected,r.context())
    require(load(job)==value,"journal mudou durante status")
    return {"status":"active","job":job,"address":m["endpoint"]["listen"][1],"seconds_remaining":max(0,(envelope["marker"]["expires_ns"]-now_ns())//1_000_000_000),"pid":owner["pid"]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    for action in ("plan","launch","run"):
        p=sub.add_parser(action);p.add_argument("slug");p.add_argument("address");p.add_argument("client");p.add_argument("seconds",type=int)
        if action!="plan":
            p.add_argument("approval")
            if action=="run":p.add_argument("job")
            for flag in ("confirm","snapshot","console"):p.add_argument("--"+flag,action="store_true")
    sub.add_parser("status").add_argument("job")
    sub.add_parser("recover").add_argument("job")
    args=parser.parse_args()
    try:
        if args.action=="recover":
            unit_scope();value={"status":recover(args.job),"job":args.job}
        elif args.action=="status":value=status(args.job)
        else:value={"plan":plan,"launch":launch,"run":run}[args.action](args)
        print(json.dumps(value,sort_keys=True),flush=True)
    except (OSError,RuntimeError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as error:
        # Fixed error only: don't print a subprocess command/output or private files.
        print("FALHA: lease externo recusado ou requer revisão ("+type(error).__name__+").",file=sys.stderr,flush=True)
        sys.exit(1)

if __name__=="__main__":main()
