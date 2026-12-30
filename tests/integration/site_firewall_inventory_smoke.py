"""Real nftables output proof on an isolated, ephemeral CI net namespace.

No command runs unless the process is on the disposable CI host and its
network namespace differs from PID 1. No source/user server is accessed.
"""
import os,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_firewall_plan import TABLE
from site_firewall_transaction import batch
from site_firewall_inventory import read_owned
from site_hosting_transaction import require
from site_firewall_ownership import inspect,owned,commit,current_boot,current_namespace,absent as no_marker

ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'}
def nft(*args,body=None):
    return subprocess.run(['/usr/sbin/nft',*args],input=body,check=True,capture_output=True,text=True,timeout=10,env=ENV).stdout

def smoke():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VPS_CONTROL_CI_DISPOSABLE')=='1'
            and os.geteuid()==0 and os.readlink('/proc/self/ns/net')!=os.readlink('/proc/1/ns/net'),
            'isolated CI network namespace required')
    protected=['8.8.8.8'];sentinel='ci_unrelated_fixture'
    nft('add','table','inet',sentinel)
    before=nft('-j','-n','list','table','inet',sentinel)
    require(read_owned(protected)=={'present':False,'addresses':[]},'absent table proof false')
    absent={'present':False,'addresses':[]}
    one={'present':True,'addresses':['1.1.1.1']}
    dual={'present':True,'addresses':['1.1.1.1','2606:4700:4700::1111']}
    boot,namespace=current_boot(),current_namespace()
    def observed(state):
        return inspect(nft('-j','-n','list','table','inet',TABLE),protected,boot,namespace) if state['present'] else no_marker()
    # The real namespace also proves kernel identity of the owned object
    # set, not just matching rules. First recreate without a marker, then
    # positively apply and record each exact transition.
    with tempfile.TemporaryDirectory() as tmp:
        marker=Path(tmp)/'owned.json'
        initial=None
        for i,(old,new) in enumerate([(absent,one),(one,absent),(absent,one),(one,dual),(dual,one),(one,dual)]):
            require(read_owned(protected)==old,'unexpected before state')
            prior=observed(old)
            body=batch(old,new,protected)
            nft('-c','-f','-',body=body)
            require(read_owned(protected)==old,'syntax check mutated firewall')
            nft('-f','-',body=body)
            if new['present']:
                print('Synthetic transition JSON:',nft('-j','-n','list','table','inet',TABLE),flush=True)
            require(read_owned(protected)==new,'unexpected after state')
            candidate=observed(new)
            if i==0:
                initial=candidate
                require(not owned(marker,candidate),'external table recognized as owned')
            if i>=2:
                if i==2:require(candidate['identity']!=initial['identity'],'recreated table identity unchanged')
                require(commit(marker,prior,candidate,applied_exactly=True) and owned(marker,candidate),'root marker proof failed')
            require(nft('-j','-n','list','table','inet',sentinel)==before,'unrelated table changed')
        print('OK root marker bound to actual boot, namespace and nft object handles; no adoption.',flush=True)
    # Same-name competing table must not be adopted or modified by create.
    try:nft('-f','-',body=batch(absent,one,protected))
    except subprocess.CalledProcessError:pass
    else:raise RuntimeError('competing table accepted')
    require(read_owned(protected)==dual,'competing table changed')
    print('Synthetic nftables JSON:',nft('-j','-n','list','table','inet',TABLE),flush=True)
    # A deliberate extra synthetic rule must be refused by the parser.
    nft('add','rule','inet',TABLE,'input','tcp','dport','22','drop')
    try:read_owned(protected)
    except (RuntimeError,ValueError):pass
    else:raise RuntimeError('unexpected rule accepted by inventory')
    require(nft('-j','-n','list','table','inet',sentinel)==before,'unrelated table changed')
    print('OK nftables fixed batches, syntax check, inverse and exact owned-table proof; extra rule refused; unrelated fixture unchanged.',flush=True)
if __name__=='__main__':smoke()
