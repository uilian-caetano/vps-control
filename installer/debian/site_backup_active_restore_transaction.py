"""Pure composition contract for restoring a live PHP site.

No service or filesystem changes occur here. A privileged implementation
must keep one maintenance lock and native Certbot locks, validate exact
publication, archive and stage, and supply a scope-swap adapter. The
reserved-site swap contract remains the authority on directory identities.
"""
import re
from site_backup_transaction import digest
from site_backup_restore_transaction import plan as scope_plan,apply as scope_apply
from site_hosting_transaction import require

HASH=re.compile(r"[a-f0-9]{64}\Z")
JOB=re.compile(r"[a-f0-9]{32}\Z")

def plan(value):
    require(type(value) is dict and set(value)=={"restore","publication"},"plano de restauração ativa inconclusivo")
    require(type(value["publication"]) is str and HASH.fullmatch(value["publication"]),"publicação ativa não comprovada")
    restore=scope_plan(value["restore"])
    require(restore["site"]["runtime"]=="php","somente restauração PHP ativa homologável")
    return {"version":1,"operation":"restore-active","restore":restore,"publication":value["publication"]}

def restore(runtime,job,approved,*,confirmed=False,downtime=False,snapshot=False):
    require(confirmed is True and downtime is True and snapshot is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and HASH.fullmatch(approved),"confirmação de restauração ativa obrigatória")
    expected=plan(runtime.preflight())
    require(digest(expected)==approved and runtime.active_original(expected) is True,"plano ou publicação mudou")
    before=expected["restore"]["scopes"]
    after={name:{"original":row["candidate"],"candidate":row["original"]} for name,row in before.items()}
    row={"version":1,"job":job,"plan":expected,"phase":"preparing"}
    runtime.record(row,initial=True)
    def phase(value):
        nonlocal row
        row={**row,"phase":value};runtime.record(row,initial=False)
    swap_started=False
    swap_finished=False
    resume_attempted=False
    try:
        phase("pausing")
        require(runtime.pause(expected) is True and runtime.paused(expected) is True,"pausa não comprovada")
        adapter=runtime.swap_adapter(expected)
        require(adapter.preflight()==expected["restore"] and adapter.observe()==before,"candidato ou origem mudou")
        phase("swapping")
        swap_started=True
        outcome=scope_apply(adapter,job,digest(expected["restore"]),confirmed=True,snapshot=True)
        require(outcome=={"status":"done","site":expected["restore"]["site"]["slug"],"originals_preserved":True}
                and adapter.observe()==after and runtime.paused(expected) is True,"troca ativa inconclusiva")
        swap_finished=True
        phase("resuming")
        resume_attempted=True
        require(runtime.resume_restored(expected) is True and runtime.active_restored(expected,after) is True,
                "publicação restaurada não comprovada")
        phase("done")
        return {"status":"done","site":expected["restore"]["site"]["slug"],"originals_preserved":True}
    except BaseException as failure:
        try:
            # If a scope swap was interrupted before acknowledgment, require
            # the inner protected journal to prove exact original inodes and
            # an explicit rollback. Never guess state from directory names.
            if swap_started and not swap_finished:
                require(runtime.inner_rolled_back(expected) is True and runtime.original_scopes(expected,before) is True,
                        "troca interrompida exige revisão")
            elif swap_finished:
                # A restart may have partially published restored files.
                # Undo only if the adapter proves the exact maintenance
                # boundary after the failed resume, with no tenant writers.
                require(resume_attempted and runtime.paused(expected) is True and runtime.restored_scopes(expected,after) is True,
                        "publicação inconclusiva; não trocar diretórios")
                phase("reverting")
                require(runtime.reverse_restored(expected,after,before) is True and runtime.original_scopes(expected,before) is True,
                        "rollback da restauração não comprovado")
            else:
                require(runtime.original_scopes(expected,before) is True,"origem anterior não comprovada")
            phase("resuming-original")
            # Explicit recovery route handles only an exact earlier journal;
            # this is never an unconditional second publication attempt.
            require(runtime.resume_original(expected) is True and runtime.active_original(expected) is True,
                    "publicação original não comprovada")
            phase("rolled_back")
        except BaseException as recovery:
            phase("review")
            raise RuntimeError("restauração ativa exige revisão; dados preservados") from recovery
        raise RuntimeError("restauração ativa recusada; origem e publicação anteriores comprovadas") from failure
