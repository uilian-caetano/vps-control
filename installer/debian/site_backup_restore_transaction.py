"""Journaled *reserved/inactive site* scope swap contract.
No actual rename, chmod, runtime operation, data read or API. A future
root adapter must hold locks, prove same filesystem, exact site/UID/tree
identities, target modes from provision manifest and authenticated archive;
stage on private same-device storage before using this contract.
Every original directory is preserved; no delete of original or candidate.
"""
import re
from site_backup_transaction import digest
from site_backup_stream_worker import validate
from site_hosting_transaction import require

HASH=re.compile(r'[a-f0-9]{64}\Z');JOB=re.compile(r'[a-f0-9]{32}\Z')
def inode(value):
    require(type(value) is list and len(value)==2 and all(type(x) is int and x>0 for x in value),'identidade de diretório inconclusiva')
    return value

def plan(value):
    require(type(value) is dict and set(value)=={'site','archive_id','manifest_sha256','fingerprint','release','protected','scopes'},
            'plano de restauração incompleto')
    ident=value['site'];validate(ident,'a'*32,1)
    require(all(type(value[k]) is str and HASH.fullmatch(value[k]) for k in ('archive_id','manifest_sha256','fingerprint','release','protected')),
            'recibo de restauração inválido')
    required={'public'}|({'app'} if ident['runtime']!='php' else set())
    scopes=value['scopes']
    require(type(scopes) is dict and required<=set(scopes)<=required|{'data'},'escopos de restauração divergentes')
    all_ids=[]
    for name,row in scopes.items():
        require(type(row) is dict and set(row)=={'original','candidate'},'identidade de escopo inválida')
        a=inode(row['original']);b=inode(row['candidate'])
        require(a!=b and a[0]==b[0],'troca exige mesmo sistema de arquivos e diretórios distintos')
        all_ids.extend((tuple(a),tuple(b)))
    require(len(set(all_ids))==len(all_ids) and len({x[0] for x in all_ids})==1,'inodes de escopo conflitantes')
    return value

def apply(runtime,job,approved,*,confirmed=False,snapshot=False):
    require(confirmed is True and snapshot is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and HASH.fullmatch(approved),'confirmação de restauração obrigatória')
    expected=plan(runtime.preflight());require(digest(expected)==approved,'plano de restauração mudou')
    names=sorted(expected['scopes']);before=expected['scopes']
    after={name:{'original':before[name]['candidate'],'candidate':before[name]['original']} for name in names}
    require(runtime.inactive(expected) is True and runtime.protected(expected) is True and runtime.observe()==before,
            'fronteira de restauração não comprovada')
    row={'version':1,'phase':'preparing','job':job,'plan':expected,'completed':[]}
    runtime.record(row,initial=True)
    def rec(phase,completed):
        nonlocal row
        row={**row,'phase':phase,'completed':list(completed)};runtime.record(row,initial=False)
    completed=[]
    try:
        for name in names:
            state={x:after[x] if x in completed else before[x] for x in names}
            require(runtime.inactive(expected) is True and runtime.protected(expected) is True
                    and runtime.observe()==state,'estado de restauração mudou')
            rec('swap-pending',completed)
            require(runtime.exchange(name,before[name]) is True,'troca de escopo inconclusiva')
            completed.append(name)
            require(runtime.observe()=={x:after[x] if x in completed else before[x] for x in names},
                    'inodes após troca divergentes')
            rec('swapping',completed)
        require(runtime.inactive(expected) is True and runtime.protected(expected) is True and runtime.observe()==after
                and runtime.verify_restored(expected) is True,'restauração não comprovada')
        # All original paths retained in the private same-device candidate.
        # No publication or deletion of original files within this contract.
        rec('committing',completed)
        require(runtime.preserve_original(expected,after) is True and runtime.observe()==after,
                'originais de restauração não comprovados')
        rec('done',completed)
        return {'status':'done','site':expected['site']['slug'],'originals_preserved':True}
    except BaseException as failure:
        try:
            require(runtime.inactive(expected) is True and runtime.protected(expected) is True,'fronteira de rollback perdeu prova')
            observed=runtime.observe()
            # Only recorded exact exchanges can be reversed. An interrupted
            # exchange before acknowledgment is preserved for review, never
            # inferred from path names or partially overwritten scopes.
            require(observed=={x:after[x] if x in completed else before[x] for x in names},'troca inconclusiva exige revisão')
            rec('rolling-back',completed)
            for name in reversed(tuple(completed)):
                require(runtime.inactive(expected) is True and runtime.observe()=={x:after[x] if x in completed else before[x] for x in names},
                        'estado de rollback mudou')
                require(runtime.exchange(name,after[name]) is True,'rollback de escopo inconclusivo')
                completed.remove(name);rec('rolling-back',completed)
            require(runtime.observe()==before and runtime.inactive(expected) is True and runtime.protected(expected) is True,
                    'restauração anterior não comprovada')
            rec('rolled_back',completed)
        except BaseException as rollback:
            rec('review',completed)
            raise RuntimeError('restauração exige revisão; dados preservados') from rollback
        raise RuntimeError('restauração recusada; diretórios originais comprovados') from failure
