"""Exact root-private originals retained on the same site filesystem.
No file contents, deletion, restore replay or path chosen by a caller.
Unknown, missing or moved directories cause refusal; a site UID cannot
forge root receipt or ownership. Scoped restore may exclude its own pending
wrapper only after its independent runtime owns and proves that inode.
"""
import os,re,stat
from pathlib import Path
from site_backup_maintenance import STORE,exact_folder
from site_backup_restore_scope import directory_identity
from site_backup_restore_promote import DIR
from site_hosting_tls_transaction import read_record
from site_hosting_transaction import require
RESTORATIONS=STORE/"restorations"
NAME=re.compile(r"\.restore-([a-f0-9]{32})\Z")

def retained(root,identity,*,history=RESTORATIONS,pending=None,recovery_pending=False):
    require(type(recovery_pending) is bool and (not recovery_pending or (pending is not None and os.geteuid()==0)),"recuperação retida inválida")
    root=Path(root);history=Path(history)
    expected={}
    if os.path.lexists(history):
        exact_folder(history,0o700)
        entries=list(history.iterdir());require(len(entries)<64,"histórico de restauração extenso")
        for entry in entries:
            require(re.fullmatch(r"[a-f0-9]{32}",entry.name),"registro de restauração desconhecido")
            exact_folder(entry,0o700);row=read_record(entry/"state.json")
            require(row.get("job")==entry.name and type(row.get("plan")) is dict
                    and type(row["plan"].get("site")) is dict,"registro de restauração divergente")
            if row["plan"]["site"]!=identity:continue
            if entry.name==pending:
                require(row.get("phase") in (("preparing","review","done","rolled_back") if recovery_pending else ("preparing",)),"restauração atual divergente");continue
            require(row.get("phase") in ("done","rolled_back"),"restauração anterior exige revisão")
            assets=read_record(entry/"candidate.json");tx=read_record(entry/"transaction.json")
            require(set(assets)=={"wrapper","candidate"} and tx.get("job")==entry.name and tx.get("phase")==row["phase"]
                    and type(tx.get("plan")) is dict and tx["plan"].get("site")==identity
                    and type(tx["plan"].get("scopes")) is dict,"recibo de originais divergente")
            name=".restore-"+entry.name;wrapper=root/name;candidate=wrapper/"candidate"
            require(list(exact_folder(wrapper,0o700))==assets["wrapper"] and list(exact_folder(candidate,0o700))==assets["candidate"]
                    and list(wrapper.iterdir())==[candidate],"originais retidos não comprovados")
            fd=os.open(candidate,DIR)
            try:
                scopes=tx["plan"]["scopes"]
                require(set(os.listdir(fd))==set(scopes),"escopos dos originais divergentes")
                for scope,pair in scopes.items():
                    require(directory_identity(fd,scope)==pair["original" if row["phase"]=="done" else "candidate"],
                            "inode retido divergente")
            finally:os.close(fd)
            expected[name]=assets
    observed={p.name for p in root.iterdir() if NAME.fullmatch(p.name)}
    require(observed==set(expected)|({".restore-"+pending} if pending is not None and (root/(".restore-"+pending)).exists() else set()),
            "diretório retido desconhecido ou ausente")
    return expected
