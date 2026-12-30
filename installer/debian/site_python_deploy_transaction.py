"""Explicit, journaled Python code replacement with verified rollback.

This coordinator is not a worker or a command endpoint. Its future adapter
must hold the panel/account locks, verify the site and release pair, stop
only the site's exact socket/service, and perform filesystem swaps as its
dedicated UID. No automatic replay after a process interruption.
"""
import re,hashlib,json
from pathlib import Path
from site_hosting_transaction import directory,journal,require
from site_python_code_swap import validate_parts,digest

SHA=re.compile(r'[a-f0-9]{64}\Z')
ID=re.compile(r'[a-f0-9]{32}\Z')
SLUG=re.compile(r'[a-z][a-z0-9-]{1,18}[a-z0-9]\Z')


def approval_digest(plan):
    material={k:v for k,v in plan.items() if k!='approval'}
    return hashlib.sha256(json.dumps(material,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()


def validate(plan):
    if not isinstance(plan,dict) or set(plan)!={'slug','site_fingerprint','job','previous','candidate','previous_parts','candidate_parts','approval'}:
        raise ValueError('plano Python invalido')
    if any(not isinstance(plan[k],str) or not SHA.fullmatch(plan[k]) for k in ('site_fingerprint','previous','candidate','approval')):
        raise ValueError('prova Python invalida')
    if not isinstance(plan['slug'],str) or not SLUG.fullmatch(plan['slug']) or not isinstance(plan['job'],str) or not ID.fullmatch(plan['job']):
        raise ValueError('identidade Python invalida')
    if digest(validate_parts(plan['previous_parts']))!=plan['previous'] or digest(validate_parts(plan['candidate_parts'],candidate=True))!=plan['candidate']:
        raise ValueError('manifesto Python divergente')
    if approval_digest(plan)!=plan['approval']:raise ValueError('autorizacao Python divergente')
    if plan['previous']==plan['candidate']:raise ValueError('codigo candidato identico')
    return dict(plan)


def apply(plan,state,runtime,*,confirm=False):
    """Execute one approved transaction. The adapter must independently prove each step."""
    plan=validate(plan);require(confirm is True,'confirmacao obrigatoria')
    state=Path(state);directory(state,private=True)
    marker=state/(plan['job']+'.json')
    # An existing marker can include a partially moved source: never continue
    # or overwrite it. A separate reviewed recovery operation will be needed.
    require(not marker.exists() and not marker.is_symlink(),'deploy anterior exige revisao')
    require(runtime.preflight(plan) is True,'plano Python mudou')
    record={'status':'preparing','plan':plan}
    journal(marker,record,initial=True)
    try:
        require(runtime.stop(plan) is True,'socket/servico Python nao suspenso')
        journal(marker,{**record,'status':'stopped'})
        # switch must verify the old and candidate manifests and retain the
        # previous exact code; never mutate venv, data, unit config or DNS.
        require(runtime.switch(plan) is True,'troca de codigo nao comprovada')
        journal(marker,{**record,'status':'switched'})
        require(runtime.start(plan) is True,'socket Python nao retomado')
        require(runtime.verify(plan,plan['candidate']) is True,'candidato Python nao comprovado')
        journal(marker,{**record,'status':'done'})
        return {'status':'done','code':plan['candidate']}
    except BaseException:
        try:
            # Restore is idempotent only for artifacts belonging to this
            # transaction, including an incomplete stop or switch.
            require(runtime.restore(plan) is True,'restauracao Python nao comprovada')
            require(runtime.verify(plan,plan['previous']) is True,'codigo anterior nao comprovado')
            journal(marker,{**record,'status':'rolled_back'})
        except BaseException:
            journal(marker,{**record,'status':'review'})
            raise
        raise
