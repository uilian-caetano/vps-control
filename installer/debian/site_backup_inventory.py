"""Read-only projection of recorded encrypted site archives.

Not a restore verification. No decryption, keys, archive content, arbitrary
path, deletion or service mutation. Root adapter must prove site generation,
hold common locks and pass strictly private managed directories.
"""
import os,stat
from pathlib import Path
from site_backup_transaction import JOB,SHA,plan,artifact,MAX_BACKUP_HISTORY
from site_backup_manifest import MAX_ARCHIVE
from site_hosting_transaction import require
from site_hosting_tls_transaction import read_record

def private(path,uid=0):
    info=path.lstat()
    require(path.resolve()==path and stat.S_ISDIR(info.st_mode) and info.st_uid==uid
            and stat.S_IMODE(info.st_mode)==0o700,"inventário de backup inseguro")
    return info

def inspected(identity,history,archives,*,owner=0,reader=read_record):
    history,archives=map(Path,(history,archives))
    private(history,owner);private(archives,owner)
    entries=sorted(history.iterdir());files=sorted(archives.iterdir())
    # Creation checks < limit *before* adding a journal. At the exact
    # limit, existing archives must still be listable and restorable.
    require(len(entries)<=MAX_BACKUP_HISTORY and len(files)<=MAX_BACKUP_HISTORY,"inventário de backup extenso")
    known={};output=[];selected={}
    for folder in entries:
        require(JOB.fullmatch(folder.name),"histórico de backup desconhecido")
        private(folder,owner)
        path=folder/"transaction.json";info=path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==owner and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==0o600 and 0<info.st_size<=65536,
                "recibo de backup inseguro")
        record=reader(path)
        require(type(record) is dict and record.get("version")==1 and record.get("job")==folder.name
                and record.get("phase") in ("done","rolled_back"),"backup anterior exige revisão")
        expected=record.get("plan")
        require(type(expected) is dict and expected.get("version")==1 and expected.get("action")=="backup-site"
                and plan({k:v for k,v in expected.items() if k not in ("version","action")})==expected,
                "plano de backup divergente")
        if record["phase"]=="rolled_back":
            require(not os.path.lexists(folder/"candidate.enc"),"candidato anterior exige revisão")
            continue
        receipt=artifact(record.get("artifact"),expected)
        name=receipt["archive_id"]+".enc"
        require(name not in known and not os.path.lexists(folder/"candidate.enc"),"publicação de backup inconclusiva")
        known[name]=receipt
        target=archives/name;st=target.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid==owner and st.st_nlink==1
                and stat.S_IMODE(st.st_mode)==0o600 and 0<st.st_size<=MAX_ARCHIVE+1024*1024,
                "arquivo registrado inseguro")
        if receipt["site"]==identity:
            selected[receipt["archive_id"]]={"receipt":receipt,"key_id":expected["key_id"],"admitted_bytes":expected["admitted_bytes"],"inode":(st.st_dev,st.st_ino),"size":st.st_size}
            output.append({"archive_id":receipt["archive_id"],"files":receipt["files"],"bytes":receipt["bytes"],
                           "encrypted_bytes":st.st_size,"recorded_at":int(info.st_mtime)})
    require({p.name for p in files}==set(known),"arquivo desconhecido exige revisão")
    return {"status":"recorded","archives":sorted(output,key=lambda row:(row["recorded_at"],row["archive_id"]),reverse=True),
            "verified_content":False,"history_remaining":MAX_BACKUP_HISTORY-len(entries)},selected

def inventory(identity,history,archives,*,owner=0,reader=read_record):
    return inspected(identity,history,archives,owner=owner,reader=reader)[0]
