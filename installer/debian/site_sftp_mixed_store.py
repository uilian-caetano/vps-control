"""Version-compatible private registry CAS for mixed credentials.

No password/hash is ever persisted in this registry. It becomes live only
when a separately verified lifecycle commits the exact file projection.
"""
import json,os
from pathlib import Path
from site_sftp_mixed_inventory import decode,encode,validate
from site_sftp_store import REGISTRY,read_bytes
from site_hosting_transaction import directory,lock,require,journal


def read_registry(state):
    state=Path(state);directory(state,private=True);path=state/REGISTRY
    if not os.path.lexists(path):return []
    return decode(json.loads(read_bytes(path,0o600)))


def commit_registry(state,expected,updated):
    state=Path(state);directory(state,private=True)
    expected=validate(expected);updated=validate(updated)
    with lock(state):
        require(read_registry(state)==expected,"inventario SFTP alterado")
        path=state/REGISTRY
        journal(path,encode(updated),initial=not os.path.lexists(path))
        require(read_registry(state)==updated,"inventario SFTP divergente")
    return updated
