"""Root-only external startup receipt, distinct from the local verifier."""
import json,os,re
from pathlib import Path
from site_sftp_alias_receipt import identity,record,RUNDIR
from site_sftp_external_transaction import require,digest
from site_sftp_external_marker_io import read,verify_envelope
from site_sftp_store import read_bytes
from site_hosting_transaction import create,directory,sync_directory
from site_sftp_systemd import listener_lines,listeners,property_value,manager_start,EXE,SERVICE

NAME="external-generation.json"

def receipt(selected,owner,envelope,proof):
    plan=envelope["marker"]["plan"]
    require(type(proof) is dict and set(proof)=={"listen","allow_users","lease","config_sha256"}
            and proof["listen"]==plan["endpoint"]["listen"] and proof["lease"]==digest(envelope["marker"])
            and isinstance(proof["config_sha256"],str) and re.fullmatch("[a-f0-9]{64}",proof["config_sha256"]),
            "recibo externo divergente")
    return {**record(selected,owner),"lease":proof["lease"],"config_sha256":proof["config_sha256"],
            "listen":proof["listen"],"scope":plan["scope"]}

def publish(selected,context):
    require(os.geteuid()==0 and selected["isolated"],"recibo externo root obrigatório")
    directory(RUNDIR);require(RUNDIR.resolve()==RUNDIR,"runtime SFTP divergente")
    env=context["marker"]
    require(verify_envelope(env,plan=env["marker"]["plan"])==context["guard"],"guard de recibo divergente")
    owner=identity(os.getpid());row=receipt(selected,owner,env,context["proof"])
    path=RUNDIR/NAME
    create(path,(json.dumps(row,sort_keys=True)+"\n").encode("ascii"),0o600);sync_directory(RUNDIR)
    require(json.loads(read_bytes(path,0o600,4096))==row and identity(os.getpid())==owner,"recibo externo mudou")
    return True

def check_listeners(raw,pid,expected):
    rows=listener_lines(raw)
    require(type(pid) is int and pid>1 and type(expected) is list and len(expected)==2 and len(set(expected))==2
            and "127.0.0.1:2222" in expected and len(rows)==2,"listeners externos inconclusivos")
    addrs=[]
    for row in rows:
        require(len(row)==6 and row[0]=="LISTEN" and set(re.findall(r"\bpid=(\d+)",row[5]))=={str(pid)},
                "listener externo não pertence ao daemon")
        addrs.append(row[3])
    require(sorted(addrs)==sorted(expected),"endpoints do listener externo divergentes")
    return True

def verify(selected,context):
    require(os.geteuid()==0 and selected["isolated"] and selected["records"],"verificação externa root obrigatória")
    env=context["marker"];plan=env["marker"]["plan"]
    require(read()==env and verify_envelope(env,plan=plan)==context["guard"],"lease externo não comprovado")
    def process():
        require(property_value("FragmentPath")=="/etc/systemd/system/"+SERVICE and not property_value("DropInPaths")
                and property_value("ControlGroup")=="/system.slice/"+SERVICE,"unidade externa divergente")
        value=property_value("MainPID")
        require(value.isdigit() and int(value)>1 and property_value("ExecMainPID")==value,"PID externo divergente")
        pid=int(value);manager_start(property_value("ExecStart"),pid,alias=True,exec_main_pid=pid)
        require(Path("/proc",value,"exe").resolve()==EXE.resolve(),"executável externo divergente")
        owner=identity(pid);check_listeners(listeners(),pid,plan["endpoint"]["listen"])
        return owner
    owner=process();row=receipt(selected,owner,env,context["proof"])
    require(json.loads(read_bytes(RUNDIR/NAME,0o600,4096))==row and process()==owner
            and verify_envelope(env,plan=plan)==context["guard"],"recibo externo não comprovado")
    return owner
