"""Read-only Python maintenance plan. Does not relax the generic APT guard.

Only a coordinated Debian 13 security-revision upgrade of the exact four
Python 3.13 runtime libraries can be proposed. Applying it will require a
fresh TOTP-authorized plan hash, install masks and independently verified
backup/maintenance; no installation is performed in this module.
"""
import hashlib,json,re,subprocess
from prepare_host import changes,require,ENV

BUNDLE={'python3.13','python3.13-minimal','libpython3.13-stdlib','libpython3.13-minimal'}
REQUIRED={'python3-venv','python3.13-venv','gunicorn','uvicorn'}
VERSION=re.compile(r'(3\.13\.[0-9]+-[0-9]+)(?:\+deb13u[1-9][0-9]*)?\Z')
PACKAGE=re.compile(r'[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?\Z')


def compare(old,new):
    return subprocess.run(['/usr/bin/dpkg','--compare-versions',old,'lt',new],env=ENV,timeout=10,check=False).returncode==0


def propose(output,*,is_upgrade=compare):
    require(isinstance(output,str) and len(output)<=128*1024,'plano APT invalido')
    upgrades={};others=[]
    for line in output.splitlines():
        require(not line.startswith(('Remv ','Purg ')),'remocao proibida')
        if not line.startswith('Inst '):continue
        parts=line.split();require(len(parts)>=4 and PACKAGE.fullmatch(parts[1]),'plano APT invalido')
        name=parts[1].split(':')[0]
        if not parts[2].startswith('['):
            others.append(line);continue
        require(name in BUNDLE and name not in upgrades and parts[2].endswith(']') and parts[3].startswith('('),'upgrade fora do escopo Python')
        old=parts[2][1:-1];new=parts[3][1:]
        a,b=VERSION.fullmatch(old),VERSION.fullmatch(new)
        require(a is not None and b is not None and a.group(1)==b.group(1) and '+deb13u' in new
                and is_upgrade(old,new),'upgrade Python fora da revisao Debian 13')
        upgrades[name]={'name':parts[1],'from':old,'to':new}
    installations=changes('\n'.join(others))
    names={n.split(':')[0] for n,_ in installations}
    require(REQUIRED<=names and len(names)==len(installations) and not names&set(upgrades),'dependencias Python divergentes')
    if upgrades:
        require(set(upgrades)==BUNDLE and len({v['from'] for v in upgrades.values()})==1
                and len({v['to'] for v in upgrades.values()})==1,'runtime Python precisa atualizar como conjunto')
        target=next(iter(upgrades.values()))['to']
        require(any(n.split(':')[0]=='python3.13-venv' and v==target for n,v in installations),'venv nao corresponde ao runtime')
    result={'component':'python','upgrades':sorted(upgrades.values(),key=lambda x:x['name']),
            'installations':[{'name':n,'to':v} for n,v in installations]}
    result['fingerprint']=hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()
    return result
