"""Root-owned single-use handoff for fixed transient per-site restore service.

The parent must hold the shared hosting dispatch lock and create a protected
result marker, independently read the exact authorized queue job, and keep
that lock until the child receipt is collected. The child must prove actual
unit confinement, match the same queue inode/digest, and obtain maintenance
locks before planning or applying. No user path, shell, or replay.
"""
import hashlib,json,os,re,stat,time
from pathlib import Path
from site_specs import SiteSpec
from site_backup_restore_unit import arguments
from site_backup_maintenance import STORE,exact_folder
from site_hosting_transaction import require,journal,sync_directory
from site_hosting_tls_transaction import read_record
from site_backup_transaction import digest
from site_publication_journal import JOB
SHA=re.compile(r"[a-f0-9]{64}\Z")
REQUESTS=STORE/"restore-requests"

def contract(params):
    require(type(params) is dict and params.get("action") in ("backup-site-restore-plan","backup-site-restore-apply"),
            "pedido de restauração inválido")
    applied=params["action"].endswith("-apply")
    keys={"action","slug","fingerprint","archive_id"}|({"approval","snapshot"} if applied else set())
    require(set(params)==keys and all(type(params[k]) is str and SHA.fullmatch(params[k])
            for k in ("fingerprint","archive_id")),
            "contrato de restauração divergente")
    SiteSpec(params["slug"],"restore.example.net")
    if applied:require(params["snapshot"] is True and type(params["approval"]) is str and SHA.fullmatch(params["approval"]),
                       "confirmação de restauração obrigatória")
    return params

def queue_proof(value):
    require(type(value) is dict and set(value)=={"identity","sha256"} and type(value["identity"]) in (tuple,list)
            and len(value["identity"])==9 and all(type(n) is int and n>=0 for n in value["identity"])
            and type(value["sha256"]) is str and SHA.fullmatch(value["sha256"]),"recibo da fila inválido")
    return {"identity":list(value["identity"]),"sha256":value["sha256"]}

def folder(root=REQUESTS,*,create=False,owner=0):
    root=Path(root)
    exact_folder(root.parent,0o700,owner)
    if create and not os.path.lexists(root):
        root.mkdir(mode=0o700);sync_directory(root.parent)
    exact_folder(root,0o700,owner)
    return root

def prepare(params,job,queue,*,root=REQUESTS,owner=0,now=None):
    require(os.geteuid()==owner and type(job) is str and JOB.fullmatch(job),"pedido root de restauração obrigatório")
    params=contract(params);proof=queue_proof(queue)
    root=folder(root,create=True,owner=owner)
    rows=list(root.iterdir());require(len(rows)<64,"histórico de restauração extenso")
    for path in rows:
        require(re.fullmatch(r"[a-f0-9-]{36}\.json",path.name) and JOB.fullmatch(path.stem)
                and read_record(path).get("phase") in ("done","rolled_back","refused"),"restauração anterior exige revisão")
    path=root/(job+".json")
    row={"version":1,"job":job,"phase":"prepared","created":int(time.time() if now is None else now),
         "request":params,"queue":proof}
    journal(path,row,initial=True)
    return path,row

def consume(slug,job,reader,operation,*,proof,root=REQUESTS,owner=0,now=None):
    require(os.geteuid()==owner and type(job) is str and JOB.fullmatch(job) and callable(proof)
            and proof() is True,"unidade de restauração não comprovada")
    root=folder(root,owner=owner);path=root/(job+".json");row=read_record(path)
    require(set(row)=={"version","job","phase","created","request","queue"} and row["version"]==1
            and row["job"]==job and row["phase"]=="prepared" and type(row["created"]) is int
            and 0<=int(time.time() if now is None else now)-row["created"]<=300,"pedido expirado ou já utilizado")
    params=contract(row["request"]);require(params["slug"]==slug,"site de restauração divergente")
    current,q=reader(job)
    require(current==params and queue_proof(q)==queue_proof(row["queue"]),"pedido da fila mudou")
    running={**row,"phase":"running"};journal(path,running)
    try:
        require(proof() is True,"unidade de restauração mudou")
        result=operation(params,job)
        if params["action"].endswith("-plan"):
            require(type(result) is dict and set(result)=={"site","archive_id","approval"}
                    and result["site"]==slug and result["archive_id"]==params["archive_id"]
                    and type(result["approval"]) is str and SHA.fullmatch(result["approval"]),"plano root inválido")
        else:
            require(type(result) is dict and set(result)=={"status","site","archive_id","originals_preserved"}
                    and result["status"] in ("done","rolled_back") and result["site"]==slug
                    and result["archive_id"]==params["archive_id"] and result["originals_preserved"] is True,
                    "recibo root inválido")
        final={**row,"phase":"rolled_back" if result.get("status")=="rolled_back" else "done","result":result}
        journal(path,final);return result
    except BaseException:
        journal(path,{**running,"phase":"refused" if params["action"].endswith("-plan") else "review"});raise

def collect(path,prepared):
    row=read_record(path)
    require(set(row)==set(prepared)|{"result"} and row["phase"] in ("done","rolled_back")
            and {**{k:v for k,v in row.items() if k!="result"},"phase":"prepared"}==prepared,
            "resultado de restauração inconclusivo")
    return row["result"]
