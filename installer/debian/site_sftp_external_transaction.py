"""Pure lease transaction ordering; no privileged executor.

An adapter must prove native locks, exact root records, kernel identity,
boot/release, endpoint ownership, unchanged admin services and live listeners.
A digest does not grant consent. An interrupted lease must fail closed.
"""
import hashlib,json,re
SHA=re.compile("[a-f0-9]{64}\\Z")
JOB=re.compile("[a-f0-9]{32}\\Z")

def require(condition,reason):
    if not condition:raise ValueError(reason)

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()

def material(endpoint,scope,*,generation,release,protected,boot,seconds):
    require(type(endpoint) is dict and endpoint.get("enabled") is True and type(endpoint.get("approval")) is str
            and SHA.fullmatch(endpoint["approval"]) and type(scope) is str and SHA.fullmatch(scope)
            and all(type(x) is str and SHA.fullmatch(x) for x in (generation,release,protected,boot))
            and type(seconds) is int and 60<=seconds<=600,"lease material not proved")
    return {"version":1,"endpoint":endpoint,"scope":scope,"generation":generation,"release":release,
            "protected":protected,"boot":boot,"seconds":seconds}

def enable(runtime,job,approved,*,confirmed=False,snapshot=False,console=False):
    require(confirmed is snapshot is console is True and type(job) is str and JOB.fullmatch(job)
            and type(approved) is str and SHA.fullmatch(approved),"explicit confirmation/snapshot/console required")
    m=runtime.preflight()
    require(digest(m)==approved and runtime.local_clear(m) is True and runtime.guard_absent(m) is True,
            "local baseline or approved material changed")
    row={"version":1,"job":job,"plan":m,"phase":"preparing","guard":None}
    runtime.record(row,initial=True)
    def phase(value,guard=None):
        nonlocal row
        row={**row,"phase":value,"guard":guard}
        runtime.record(row,initial=False)
    try:
        # Exact new table, kernel timeout, no external listener yet.
        require(runtime.preflight()==m and runtime.local_clear(m) is True and runtime.guard_absent(m) is True,"baseline changed")
        phase("guarding")
        g=runtime.install_guard(m)
        require(type(g) is dict and runtime.prove_guard(m,g,active=True) is True and runtime.local_clear(m) is True,
                "guard missing or unknown listener")
        phase("guarded",g)
        require(runtime.write_lease(m,g) is True and runtime.prove_guard(m,g,active=True) is True,
                "lease marker/guard not proved")
        phase("starting",g)
        require(runtime.start_external(m,g) is True and runtime.prove_external(m,g) is True
                and runtime.protected(m) is True,"external listener proof failed")
        phase("done",g)
        return {"status":"done","plan":approved,"guard":g}
    except BaseException as exc:
        try:
            # Recover only the exact owned lease. Never remove an unknown
            # table or the packet guard before local-only is independently proved.
            g=runtime.exact_owned_guard(m)
            if g is not None:
                require(runtime.fence(m,g) is True and runtime.prove_guard(m,g,active=False) is True,
                        "cannot prove external traffic fenced")
                require(runtime.clear_lease(m,g) is True,"lease cleanup unproved")
                require(runtime.recover_local(m,g) is True and runtime.local_clear(m) is True
                        and runtime.protected(m) is True,"local listener not proved")
                require(runtime.remove_guard(m,g) is True and runtime.guard_absent(m) is True,"guard cleanup failed")
            else:
                require(runtime.guard_absent(m) is True and runtime.local_clear(m) is True
                        and runtime.lease_absent(m) is True and runtime.protected(m) is True,
                        "unowned or uncertain mutation")
            phase("rolled_back")
        except BaseException as rollback:
            phase("review",row["guard"])
            raise RuntimeError("external lease requires review; preserve firewall guard") from rollback
        raise RuntimeError("external lease refused; local baseline proved") from exc

def revoke(runtime,row):
    require(type(row) is dict and set(row)=={"version","job","plan","phase","guard"}
            and row["version"]==1 and row["phase"]=="done" and JOB.fullmatch(row["job"])
            and type(row["guard"]) is dict,"only exact committed lease")
    m=row["plan"];g=row["guard"]
    require(runtime.exact_owned_guard(m)==g and runtime.protected(m) is True,"owned lease changed")
    runtime.record({**row,"phase":"closing"},initial=False)
    # Fencing is first, even on active or expired lease. Never re-enable on failure.
    require(runtime.fence(m,g) is True and runtime.prove_guard(m,g,active=False) is True,"external traffic not fenced")
    require(runtime.clear_lease(m,g) is True and runtime.recover_local(m,g) is True
            and runtime.local_clear(m) is True and runtime.protected(m) is True,"local restoration unproved")
    require(runtime.remove_guard(m,g) is True and runtime.guard_absent(m) is True,"guard cleanup unproved")
    runtime.record({**row,"phase":"closed"},initial=False)
    return {"status":"closed"}
