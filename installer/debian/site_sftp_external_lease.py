"""Pure, boot-bound lease marker contract. No filesystem or runtime activation."""
import copy
from site_sftp_external_transaction import material,digest,require,JOB
from site_sftp_external_plan import firewall_candidate
from site_sftp_external_guard_probe import LIVE_TABLE,TABLE

def validate_plan(plan):
    require(type(plan) is dict and set(plan)=={"version","endpoint","scope","generation","release","protected","boot","seconds"}
            and type(plan["version"]) is int and plan["version"]==1,"manifesto inválido")
    firewall_candidate(plan["endpoint"])
    require(material(plan["endpoint"],plan["scope"],generation=plan["generation"],
                     release=plan["release"],protected=plan["protected"],boot=plan["boot"],
                     seconds=plan["seconds"])==plan,"manifesto divergente")

def validate_guard(plan,guard):
    require(type(guard) is dict and set(guard)=={"table","set","chain","rules","approval","timeout","table_name"}
            and guard["table_name"] in (LIVE_TABLE,TABLE)
            and guard["approval"]==plan["endpoint"]["approval"] and guard["timeout"]==plan["seconds"]
            and all(type(guard[k]) is int and guard[k]>0 for k in ("table","set","chain"))
            and type(guard["rules"]) is list and len(guard["rules"])==3
            and all(type(x) is int and x>0 for x in guard["rules"])
            and len(set(guard["rules"]))==3,"identidade de guard inválida")

def marker(plan,guard,job,issued_ns):
    validate_plan(plan);validate_guard(plan,guard)
    require(type(job) is str and JOB.fullmatch(job) and type(issued_ns) is int
            and 0<=issued_ns<2**63-600_000_000_000,"identidade/relógio inválido")
    return {"version":1,"job":job,"plan":copy.deepcopy(plan),"approval":digest(plan),"guard":copy.deepcopy(guard),
            "issued_ns":issued_ns,"expires_ns":issued_ns+plan["seconds"]*1_000_000_000}

def active_marker(row,*,plan,guard,boot,now_ns):
    """Call only after independent root ownership and live kernel guard proof.

    Uses boot-monotonic time, never wall clock; matching digest alone is not consent.
    """
    require(type(row) is dict and set(row)=={"version","job","plan","approval","guard","issued_ns","expires_ns"},
            "marcador desconhecido")
    require(type(row["version"]) is int and row["version"]==1
            and row==marker(plan,guard,row["job"],row["issued_ns"])
            and type(row["expires_ns"]) is int and boot==plan["boot"]
            and type(now_ns) is int and row["issued_ns"]<=now_ns<row["expires_ns"],
            "marcador expirado ou divergente")
    return True
