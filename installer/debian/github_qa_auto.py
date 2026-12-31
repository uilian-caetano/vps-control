"""Fail-closed policy for optional unattended QA updates.

No I/O or scheduling here. Trusted worker persists transitions atomically before
applying a verified artifact; enabling/disabling requires an explicit TOTP job.
A crash or failed deployment never triggers an automatic replay.
"""
from github_qa_policy import SHA, BUILD
from github_qa_schedule import default as default_schedule,next_check

INTERVAL = 15 * 60
MIN_FREE_BYTES = 512 * 1024 * 1024
STATES = {"disabled", "waiting", "installing", "blocked"}
FIELDS = {"enabled", "status", "next_check", "last_sha", "last_build"}


def validate(state):
    if not isinstance(state, dict) or set(state) != FIELDS:
        raise ValueError("estado automatico invalido")
    enabled, status, due, sha, build = (state[k] for k in ("enabled", "status", "next_check", "last_sha", "last_build"))
    if type(enabled) is not bool or not isinstance(status,str) or status not in STATES or type(due) is not int or not 0 <= due < 2**63:
        raise ValueError("estado automatico invalido")
    if (sha is None) != (build is None) or (sha is not None and (not isinstance(sha, str) or not SHA.fullmatch(sha) or not isinstance(build, str) or not BUILD.fullmatch(build))):
        raise ValueError("revisao automatica invalida")
    if enabled != (status in {"waiting", "installing"}) or (status == "installing" and sha is None):
        raise ValueError("transicao automatica invalida")
    return dict(state)


def default():
    return validate({"enabled": False, "status": "disabled", "next_check": 0, "last_sha": None, "last_build": None})


def configure(state, enabled, now,*,schedule=None):
    state = validate(state)
    if type(enabled) is not bool or type(now) is not int or now < 0:
        raise ValueError("configuracao automatica invalida")
    if state["status"] == "installing":
        raise ValueError("instalacao requer revisao")
    return validate({**state, "enabled": enabled, "status": "waiting" if enabled else "disabled", "next_check": next_check(default_schedule() if schedule is None else schedule,now) if enabled else 0})


def due(state, now, free_bytes):
    state = validate(state)
    return state["status"] == "waiting" and type(now) is int and now >= state["next_check"] and type(free_bytes) is int and free_bytes >= MIN_FREE_BYTES


def defer(state, now,*,schedule=None):
    state = validate(state)
    if state["status"] != "waiting" or type(now) is not int or now < 0:
        raise ValueError("espera automatica invalida")
    return validate({**state, "next_check": next_check(default_schedule() if schedule is None else schedule,now)})


def begin(state, candidate, current_build, now):
    state = validate(state)
    if state["status"] != "waiting" or type(now) is not int or now < state["next_check"] or not isinstance(candidate, dict) or set(candidate) != {"latest", "sha", "build"} or candidate["latest"] is not True:
        raise ValueError("candidato automatico invalido")
    sha, build = candidate["sha"], candidate["build"]
    if not isinstance(sha, str) or not SHA.fullmatch(sha) or not isinstance(build, str) or not BUILD.fullmatch(build) or not isinstance(current_build, str) or not BUILD.fullmatch(current_build) or int(build) <= int(current_build) or sha == state["last_sha"] or (state["last_build"] is not None and int(build) <= int(state["last_build"])):
        raise ValueError("revisao antiga ou tentativa repetida")
    return validate({**state, "status": "installing", "last_sha": sha, "last_build": build})


def finish(state, success, now,*,schedule=None):
    state = validate(state)
    if state["status"] != "installing" or type(success) is not bool or type(now) is not int or now < 0:
        raise ValueError("resultado automatico invalido")
    return validate({**state, "enabled": success, "status": "waiting" if success else "blocked", "next_check": next_check(default_schedule() if schedule is None else schedule,now) if success else 0})


def pause(state):
    """Fail closed after a review barrier, including before deployment."""
    state=validate(state)
    return validate({**state,"enabled":False,"status":"blocked","next_check":0})
