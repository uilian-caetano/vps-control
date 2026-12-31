"""Draft root recovery for the exact current journal; no activation."""
import json,os
from site_sftp_external_runtime import Runtime,CONTROL,LAST,LEASE,locks,candidate,table_absent,stable_local,proved_guard
from site_sftp_external_marker_io import read,unique
from site_sftp_external_transaction import require,digest,JOB
from site_sftp_external_lease import validate_plan,validate_guard,marker
from site_sftp_alias_coordinator import committed
from site_sftp_store import read_bytes
from site_hosting_transaction import directory

def load(job):
    directory(CONTROL,private=True)
    require({p.name for p in CONTROL.iterdir()}=={"transaction.json"},"controle contém arquivo inesperado")
    value=json.loads(read_bytes(CONTROL/"transaction.json",0o600,65536),object_pairs_hook=unique)
    require(type(value) is dict and set(value)=={"row","grants","host"},"controle divergente")
    row=value["row"]
    require(type(row) is dict and set(row)=={"version","job","plan","phase","guard"}
            and type(row["version"]) is int and row["version"]==1 and row["job"]==job and JOB.fullmatch(job)
            and row["phase"] in {"preparing","guarding","guarded","starting","done","closing","review","closed","rolled_back"},"journal inválido")
    validate_plan(row["plan"])
    if row["guard"] is not None:validate_guard(row["plan"],row["guard"])
    return value

def recover(job):
    require(type(job) is str and JOB.fullmatch(job),"job inválido")
    with locks() as ids:
        if not os.path.lexists(CONTROL):
            require(not os.path.lexists(LEASE) and table_absent(),"guard ou marcador sem journal")
            return "absent"
        value=load(job);row=value["row"];m=row["plan"];g=row["guard"]
        r=Runtime(m["endpoint"],value["grants"],m["seconds"],job,ids)
        r.plan=m;r.g=g;r.host=value["host"]
        # Restore only an exact known guard, never speculate about a table
        # created before its handles were durably recorded.
        if not table_absent():
            require(g is not None and r.exact_owned_guard(m)==g,"guard desconhecido; preserve barreira")
            require(r.fence(m,g),"não foi possível fechar a origem")
        else:
            require(not os.path.lexists(LEASE),"marcador sem guard")
        # Recompute from current canonical registry only after external fence.
        p,selected,ext,host=candidate(m["endpoint"],value["grants"],m["seconds"])
        require(p==m and host==r.host,"baseline mudou; preserve barreira fechada")
        r.selected=selected;r.ext=ext
        if not table_absent():
            envelope=read()
            if envelope is not None:
                saved=envelope["marker"]
                require(envelope["grants"]==value["grants"] and saved==marker(m,g,job,saved["issued_ns"]),
                        "marcador não pertence ao journal")
            r.envelope=envelope
            r.record({**row,"phase":"closing"},initial=False)
            require(r.clear_lease(m,g) and r.recover_local(m,g) and r.local_clear(m)
                    and r.protected(m) and r.remove_guard(m,g),"recuperação local não comprovada")
        else:require(stable_local(selected),"baseline local não comprovada")
        r.record({**row,"phase":"closed"},initial=False)
        require(r.finish(),"recibo de recuperação não comprovado")
        return "closed"
