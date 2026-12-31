"""Journaled site backup contract; privileged adapter not yet connected.

The approved material binds the site UID and generation, service configuration,
capacity ceiling, dedicated key identity (not key bytes), and destination
policy. No publish until verified archive and exact service restoration.
The root adapter must hold shared locks and prove no new or existing writers,
run capture/stage under site UID and encryption under a separate key-only UID,
and only handle exactly allocated job-private resources.
"""
import hashlib,json,re
from site_backup_manifest import MAX_TOTAL,site_identity
from site_specs import SiteSpec
from site_hosting_transaction import require

SHA=re.compile(r'[a-f0-9]{64}\Z')
JOB=re.compile(r'[a-f0-9]{32}\Z')
MAX_BACKUP_HISTORY=64
EXTENDED_SQLITE_READER_BUILD=328
EXTENDED_SQLITE_WRITER_BUILD=329

def extended_sqlite_supported(pair):
    """Caller has independently proved the actual installed/rollback trees."""
    return (type(pair) is dict and set(pair)=={"active","rollback"}
            and type(pair["active"]) is int and type(pair["rollback"]) is int
            and pair["active"]>=EXTENDED_SQLITE_WRITER_BUILD
            and pair["active"]>pair["rollback"]>=EXTENDED_SQLITE_READER_BUILD)

def digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()

def plan(state):
    keys={'site','release','services','source','key_id','destination','admitted_bytes','dedicated_cipher_uid'}
    require(type(state) is dict and set(state)==keys,'plano de backup inconclusivo')
    site=state['site'];require(type(site) is dict and set(site)=={'slug','domain','site_id','created_at','uid','runtime'},'identidade de backup inválida')
    target=SiteSpec(site['slug'],site['domain'],local=site['domain'].endswith('.test'))
    require(site_identity(target,site['site_id'],site['created_at'],site['uid'],runtime=site['runtime'])==site,
            'identidade de backup divergente')
    require(all(type(state[k]) is str and SHA.fullmatch(state[k]) for k in ('release','services','source','key_id','destination')),
            'limite de backup não comprovado')
    require(type(state['admitted_bytes']) is int and 0<state['admitted_bytes']<=MAX_TOTAL
            and type(state['dedicated_cipher_uid']) is int and state['dedicated_cipher_uid']>0
            and state['dedicated_cipher_uid']!=site['uid'],'capacidade ou chave independente não comprovada')
    return {'version':1,'action':'backup-site',**state}

def artifact(value,expected):
    require(type(value) is dict and set(value)=={'site','archive_id','cipher_sha256','manifest_sha256','files','bytes'}
            and value['site']==expected['site']
            and all(type(value[k]) is str and SHA.fullmatch(value[k]) for k in ('archive_id','cipher_sha256','manifest_sha256'))
            and type(value['files']) is int and 0<=value['files']<=4096
            and type(value['bytes']) is int and 0<=value['bytes']<=expected['admitted_bytes'],
            'prova de arquivo de backup divergente')
    return value

def backup(runtime,job,approved,*,confirmed=False):
    require(confirmed is True and type(job) is str and JOB.fullmatch(job) and type(approved) is str and SHA.fullmatch(approved),
            'confirmação de backup obrigatória')
    expected=plan(runtime.preflight())
    require(digest(expected)==approved,'plano de backup mudou')
    row={'version':1,'job':job,'plan':expected,'phase':'preparing'}
    runtime.record(row,initial=True)
    proof=None;resumed=False;resume_attempted=False;retired=False;retire_attempted=False;commit_attempted=False
    def advance(phase):
        nonlocal row
        row={**row,'phase':phase}
        if proof is not None:row={**row,'artifact':proof}
        runtime.record(row,initial=False)
    try:
        advance('quiescing')
        require(runtime.quiesce(expected) is True and runtime.quiescent(expected) is True,'origem não quiescente')
        advance('capturing')
        proof=artifact(runtime.capture_encrypt(expected,job),expected)
        require(runtime.quiescent(expected) is True and runtime.verify_candidate(expected,proof) is True,
                'cópia de backup não comprovada')
        # Retire plaintext while the site UID is still exclusive, before
        # resuming a published website whose workers could race cleanup.
        advance('cleaning')
        retire_attempted=True
        require(runtime.retire_plaintext(expected,job) is True,'staging privado não retirado')
        retired=True
        advance('resuming')
        resume_attempted=True
        require(runtime.resume(expected) is True and runtime.services_restored(expected) is True,
                'runtime anterior não restaurado')
        resumed=True
        advance('committing')
        commit_attempted=True
        require(runtime.commit_candidate(expected,proof) is True and runtime.published(expected,proof) is True
                and runtime.services_restored(expected) is True,'arquivo publicado não comprovado')
        advance('done')
        return proof
    except BaseException as failure:
        try:
            # Cleanup must precede resumption while possible. A cleanup
            # failure must never strand a healthy site in maintenance mode;
            # attempt exact resumption once regardless, preserving evidence.
            if not retired and not retire_attempted:
                retire_attempted=True
                try:retired=runtime.retire_plaintext(expected,job) is True
                except BaseException:retired=False
            if not resumed and not resume_attempted:
                resume_attempted=True
                resumed=runtime.resume(expected) is True
            require(resumed and runtime.services_restored(expected) is True,'runtime anterior não comprovado')
            require(retired,'staging exige revisão')
            if commit_attempted:
                # Publication may have occurred before an exception; preserve
                # all ciphertext, require administrative review.
                raise RuntimeError('publicação inconclusiva')
            require(runtime.discard_unpublished_exact(expected,job,proof) is True,'candidato exige revisão')
            advance('rolled_back')
        except BaseException as rollback:
            advance('review')
            raise RuntimeError('backup exige revisão administrativa') from rollback
        raise RuntimeError('backup recusado; runtime anterior comprovado') from failure
