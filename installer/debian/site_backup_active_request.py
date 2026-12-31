"""Single-use root handoff for active PHP backup; native locks bind the parent.
No user-supplied command path or service name. The actual queue receipt and
native Certbot lock identities are independently rechecked by the child.
"""
import os,re,time
from pathlib import Path
from site_specs import SiteSpec
from site_backup_restore_request import queue_proof,folder
from site_backup_active_locks import prove as native_proof
from site_backup_maintenance import STORE
from site_hosting_transaction import require,journal
from site_hosting_tls_transaction import read_record
from site_publication_journal import JOB
SHA=re.compile(r"[a-f0-9]{64}\Z")
REQUESTS=STORE/"active-requests"
RESTORE_ACTIONS={"backup-active-restore-plan","backup-active-restore-apply"}
ACTIONS={"backup-active-plan","backup-active-apply"}|RESTORE_ACTIONS

def contract(params):
    require(type(params) is dict and params.get("action") in ACTIONS,"pedido ativo inválido")
    if params["action"] in RESTORE_ACTIONS:
        from site_backup_active_restore_runtime import contract as restore_contract
        return restore_contract(params)
    apply=params["action"].endswith("-apply")
    keys={"action","slug","fingerprint","admitted_bytes"}|({"approval","snapshot","downtime"} if apply else set())
    require(set(params)==keys and type(params["fingerprint"]) is str and SHA.fullmatch(params["fingerprint"])
            and type(params["admitted_bytes"]) is int and params["admitted_bytes"] in (1<<20,4<<20,8<<20,16<<20,32<<20),
            "contrato de backup ativo divergente")
    SiteSpec(params["slug"],"backup.example.net")
    if apply:
        require(params["snapshot"] is params["downtime"] is True and type(params["approval"]) is str
                and SHA.fullmatch(params["approval"]),"pausa e snapshot obrigatórios")
    return params

def result_contract(params,result):
    require(type(result) is dict,"resultado de backup ativo inválido")
    if params["action"] in RESTORE_ACTIONS:
        if params["action"].endswith("-plan"):
            require(set(result)=={"site","archive_id","approval"} and result["site"]==params["slug"]
                    and result["archive_id"]==params["archive_id"] and type(result["approval"]) is str
                    and SHA.fullmatch(result["approval"]),"plano de restauração ativa divergente")
        else:
            require(set(result)=={"status","site","archive_id","originals_preserved"}
                    and result["status"] in ("done","rolled_back") and result["site"]==params["slug"]
                    and result["archive_id"]==params["archive_id"] and result["originals_preserved"] is True,
                    "recibo de restauração ativa divergente")
        return result
    if params["action"].endswith("-plan"):
        require(set(result)=={"site","admitted_bytes","approval"} and result["site"]==params["slug"]
                and result["admitted_bytes"]==params["admitted_bytes"] and type(result["approval"]) is str
                and SHA.fullmatch(result["approval"]),"plano de backup ativo divergente")
    else:
        require(set(result)=={"site","archive_id","cipher_sha256","manifest_sha256","files","bytes"}
                and type(result["site"]) is dict and result["site"].get("slug")==params["slug"]
                and result["site"].get("runtime")=="php"
                and all(type(result[k]) is str and SHA.fullmatch(result[k]) for k in ("archive_id","cipher_sha256","manifest_sha256"))
                and type(result["files"]) is int and 0<=result["files"]<=4096 and type(result["bytes"]) is int
                and 0<=result["bytes"]<=params["admitted_bytes"],"artefato ativo divergente")
    return result

def receipts(*,root=REQUESTS,owner=0):
    """Root-private bounded ledger; unknown records fail closed."""
    require(os.geteuid()==owner,"inventário ativo exige coordenador")
    if not os.path.lexists(root):return []
    root=folder(root,owner=owner);entries=sorted(root.iterdir())
    require(len(entries)<=64,"histórico de backup ativo extenso")
    rows=[]
    for path in entries:
        require(path.suffix==".json" and JOB.fullmatch(path.stem),"histórico de backup ativo divergente")
        row=read_record(path)
        phase=row.get("phase");keys={"version","job","phase","created","request","queue","native"}
        require(phase in ("prepared","running","review","done","refused","recovered")
                and set(row)==(keys|{"result"} if phase=="done" else keys)
                and row["version"]==1 and row["job"]==path.stem
                and type(row["created"]) is int and row["created"]>0
                and type(row["native"]) is dict,"recibo de backup ativo divergente")
        contract(row["request"]);queue_proof(row["queue"])
        if phase=="done":result_contract(row["request"],row["result"])
        rows.append(row)
    return rows

def pending(*,root=REQUESTS,owner=0):
    return any(row["phase"] in ("prepared","running","review") for row in receipts(root=root,owner=owner))

def require_clear(*,include_external=True):
    from site_sftp_external_block import busy as external_busy
    require(not include_external or not external_busy(),"lease SFTP ou recuperação externa ativa")
    from site_log_migration import pending as log_pending
    require(not pending() and not log_pending(),"recuperação de site ativo ou logs pendente")

def prepare(params,job,queue,native,*,root=REQUESTS,owner=0,now=None,prove=native_proof):
    require(os.geteuid()==owner and type(job) is str and JOB.fullmatch(job) and prove(native) is True,
            "handoff ativo sem locks nativos")
    params=contract(params);q=queue_proof(queue);root=folder(root,create=True,owner=owner)
    rows=receipts(root=root,owner=owner);require(len(rows)<64,"histórico de backup ativo extenso")
    require(all(row["phase"] in ("done","refused","recovered") for row in rows),
            "backup ativo anterior exige revisão")
    row={"version":1,"job":job,"phase":"prepared","created":int(time.time() if now is None else now),
         "request":params,"queue":q,"native":native}
    path=root/(job+".json");journal(path,row,initial=True);return path,row

def consume(slug,job,reader,operation,*,unit_proof,root=REQUESTS,owner=0,now=None,prove=native_proof):
    require(os.geteuid()==owner and JOB.fullmatch(job) and unit_proof() is True,"unidade de backup ativo não comprovada")
    root=folder(root,owner=owner);path=root/(job+".json");row=read_record(path)
    require(set(row)=={"version","job","phase","created","request","queue","native"} and row["version"]==1
            and row["job"]==job and row["phase"]=="prepared" and type(row["created"]) is int
            and 0<=int(time.time() if now is None else now)-row["created"]<=300,"pedido ativo expirado ou já utilizado")
    params=contract(row["request"])
    require(params["slug"]==slug and prove(row["native"]) is True,"site ou locks do pedido divergentes")
    current,q=reader(job)
    require(current==params and queue_proof(q)==queue_proof(row["queue"]),"pedido ativo da fila mudou")
    running={**row,"phase":"running"};journal(path,running)
    try:
        require(unit_proof() is True and prove(row["native"]) is True,"fronteira ativa mudou")
        result=result_contract(params,operation(params,job,row["native"]))
        require(prove(row["native"]) is True,"locks perdidos após backup")
        journal(path,{**row,"phase":"done","result":result});return result
    except BaseException:
        journal(path,{**running,"phase":"refused" if params["action"].endswith("-plan") else "review"});raise

def collect(path,prepared):
    row=read_record(path)
    require(set(row)==set(prepared)|{"result"} and row["phase"]=="done"
            and {**{k:v for k,v in row.items() if k!="result"},"phase":"prepared"}==prepared,"resultado de backup ativo inconclusivo")
    return result_contract(prepared["request"],row["result"])
