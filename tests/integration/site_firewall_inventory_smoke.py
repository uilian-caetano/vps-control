"""Real nftables output proof on an isolated, ephemeral CI net namespace.

No command runs unless the process is on the disposable CI host and its
network namespace differs from PID 1. No source/user server is accessed.
"""
import os,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_firewall_plan import TABLE,render
from site_firewall_inventory import read_owned
from site_hosting_transaction import require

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
    nft('-f','-',body=render(['1.1.1.1','2606:4700:4700::1111'],protected))
    print('Synthetic nftables JSON:',nft('-j','-n','list','table','inet',TABLE),flush=True)
    require(read_owned(protected)=={'present':True,'addresses':['1.1.1.1','2606:4700:4700::1111']},'nft JSON proof mismatch')
    require(nft('-j','-n','list','table','inet',sentinel)==before,'unrelated table changed')
    # A deliberate extra synthetic rule must be refused by the parser.
    nft('add','rule','inet',TABLE,'input','tcp','dport','22','drop')
    try:read_owned(protected)
    except (RuntimeError,ValueError):pass
    else:raise RuntimeError('unexpected rule accepted by inventory')
    require(nft('-j','-n','list','table','inet',sentinel)==before,'unrelated table changed')
    print('OK nftables owned-table proof; extra rule refused; unrelated fixture unchanged.',flush=True)
if __name__=='__main__':smoke()
