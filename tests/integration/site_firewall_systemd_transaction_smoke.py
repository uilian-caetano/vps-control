"""Real nftables transaction proof, only network-none disposable systemd."""
import json,os,subprocess,sys,uuid
from pathlib import Path
APP=Path("/opt/vps-control-panel")
sys.path.insert(0,str(APP/"installer/debian"))
from site_firewall_runtime import Runtime,execute,disposable,FIXTURE
from site_firewall_ownership import snapshot,owned,absent,inspect
from site_firewall_transaction import digest
from site_firewall_inventory import TABLE,ENV,parse
from site_hosting_transaction import require
from site_hosting_tls_transaction import read_record
PROTECTED=["8.8.8.8"]
RELEASE="a"*64
SERVICES="b"*64
MARKER=FIXTURE/"ownership.json";HISTORY=FIXTURE/"jobs"
def nft(*args):
    return subprocess.run(["/usr/sbin/nft",*args],check=True,capture_output=True,text=True,timeout=10,env=ENV).stdout
def apply(action,address,*,fail=False):
    before=snapshot(PROTECTED);job=uuid.uuid4().hex
    def services():
        # Deliberate simulated loss of service proof only after an actual
        # kernel change. Rollback must reprove original exactly.
        if fail and snapshot(PROTECTED)!=before:return "c"*64
        return SERVICES
    rt=Runtime(MARKER,HISTORY,action,address,job,lambda:PROTECTED,lambda:RELEASE,services)
    rt.preflight();approved=digest(rt.plan)
    flags={"confirmed":True,"snapshot":True,"console":True} # disposable fixture only
    if fail:
        try:execute(rt,approved,**flags)
        except RuntimeError:pass
        else:raise RuntimeError("fixture failure not rolled back")
        require(read_record(HISTORY/(job+".json"))["phase"]=="rolled_back" and snapshot(PROTECTED)==before
                and owned(MARKER,before),"real rollback not proved")
    else:
        result=execute(rt,approved,**flags);observed=snapshot(PROTECTED)
        require(result=={"status":"done","count":len(observed["addresses"])} and read_record(HISTORY/(job+".json"))["phase"]=="done"
                and owned(MARKER,observed),"real firewall commit not proved")
    return snapshot(PROTECTED)
def main():
    require(disposable() and not os.path.lexists(FIXTURE),"network-none disposable fixture only")
    FIXTURE.mkdir(mode=0o700);HISTORY.mkdir(mode=0o700)
    nft("create","table","inet","fixture_foreign_guard")
    sentinel=nft("-j","-n","list","table","inet","fixture_foreign_guard")
    try:
        require(snapshot(PROTECTED)==absent() and owned(MARKER,absent()),"fixture table already exists")
        # First-time failure must delete precisely the created table by handle.
        apply("block","1.1.1.1",fail=True)
        require(snapshot(PROTECTED)==absent() and not MARKER.exists(),"first rollback retained table/marker")
        first=apply("block","1.1.1.1")
        require(first["addresses"]==["1.1.1.1"],"first IP block not proved")
        two=apply("block","2001:4860:4860::8844")
        require(two["identity"]==first["identity"] and len(two["addresses"])==2,"IPv6 block altered kernel handles")
        apply("block","9.9.9.9",fail=True)
        require(snapshot(PROTECTED)==two,"element rollback changed objects")
        last=apply("unblock","1.1.1.1")
        require(last["identity"]==first["identity"] and last["addresses"]==["2001:4860:4860::8844"],"unblock not exact")
        require(nft("-j","-n","list","table","inet","fixture_foreign_guard")==sentinel,"unrelated table changed")
        # Cleanup ONLY fixture's proved table; production never executes this.
        raw=nft("-j","-n","list","table","inet",TABLE)
        require(owned(MARKER,inspect(raw,PROTECTED,rt_boot(),rt_ns())),"fixture owner proof lost")
        handle=next(row["table"]["handle"] for row in parse(raw) if "table" in row)
        nft("delete","table","inet","handle",str(handle));MARKER.unlink()
    finally:
        nft("delete","table","inet","fixture_foreign_guard")
    print("OK disposable real nftables IPv4/IPv6 block/unblock, exact kernel identities, rollback by handle and unchanged foreign sentinel.",flush=True)
def rt_boot():
    from site_firewall_ownership import current_boot
    return current_boot()
def rt_ns():
    from site_firewall_ownership import current_namespace
    return current_namespace()
if __name__=="__main__":main()
