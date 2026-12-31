"""Initial Python HTTP transition: exact Nginx files only, no PHP mutation.

The trusted caller holds the panel maintenance/account locks and verifies the
persisted runtime, inventory and capacity. TLS has a separate transaction.
"""
from pathlib import Path
import os

from site_hosting_transaction import (
    TransactionError, check_file, check_link, create, digest, directory,
    journal, lock, parents, require, sync_directory)
from site_hosting_tls_transaction import read_record
from site_python_runtime import app_for
from site_python_publication import plan


def record_for(target, candidate, status):
    app = app_for(target)
    filename = "vps-site-" + app.site.slug + ".conf"
    key = "etc/nginx/sites-available/" + filename
    names = [target.site.domain] + sorted(set(target.names) - {target.site.domain})
    require(not app.site.local and candidate["nginx_file"] == key
            and candidate["stack"] == target.runtime
            and candidate["domains"] == names
            and status in {"preparing", "active", "rolled_back", "review"},
            "identidade HTTP Python divergente")
    return {"slug": app.site.slug, "domains": names,
            "runtime": target.runtime, "fingerprint": target.fingerprint,
            "status": status, "enabled": "etc/nginx/sites-enabled/" + filename,
            "files": {key: digest(candidate["original"].encode("ascii"))}}


def verify_http(target, candidate, *, base, state, tls=False):
    """Verify active ownership, not a mutable application response."""
    base, state = Path(base), Path(state)
    directory(state, private=True)
    expected = record_for(target, candidate, "active")
    require(read_record(state/(target.site.slug+".json")) == expected,
            "diario HTTP Python divergente")
    path, link = base/candidate["nginx_file"], base/expected["enabled"]
    parents(base, path); parents(base, link)
    check_link(link, path)
    check_file(path, candidate["https" if tls else "original"].encode("ascii"))
    return True


def activate(target, ips, answers, occupied, *, base, state, preflight,
             syntax, reload_nginx, probe, mark_active, restore_reserved,
             probe_previous, contact=None, retry=False):
    """Create only one exact Nginx host and link; preserve app and units.

    Retry is permitted only after a proven clean rollback for the exact
    fingerprint, and a new explicit authorization. A partial write or
    inconclusive rollback stays review, with no replay or automatic cleanup.
    """
    require(type(retry) is bool, "tentativa invalida")
    app=app_for(target)
    candidate=plan(app,list(target.names),ips,answers,occupied,contact=contact)
    base,state=Path(base),Path(state)
    directory(state,private=True)
    record=record_for(target,candidate,"preparing")
    path=base/candidate["nginx_file"]; link=base/record["enabled"]
    marker=state/(target.site.slug+".json")
    tls_marker=state/("tls-"+target.site.slug+".json")
    backup=state/("tls-"+target.site.slug+"-http.conf")
    for item in (path,link):parents(base,item)
    data=candidate["original"].encode("ascii")
    with lock(state):
        if retry:
            require(read_record(marker)==record_for(target,candidate,"rolled_back"),
                    "rollback HTTP Python nao comprovado")
        else:
            require(not os.path.lexists(marker),"operacao anterior exige revisao")
        require(not any(os.path.lexists(item) for item in (path,link,tls_marker,backup)),
                "destino HTTP/TLS ocupado")
        preflight(candidate)
        journal(marker,record,initial=not retry)
        created=[]
        reload_attempted=commit_attempted=False
        try:
            create(path,data,0o644);created.append(path);sync_directory(path.parent)
            os.symlink(str(path),link);created.append(link);sync_directory(link.parent)
            syntax()
            reload_attempted=True
            reload_nginx()
            probe(candidate)
            check_file(path,data);check_link(link,path)
            commit_attempted=True
            mark_active(candidate)
            journal(marker,record_for(target,candidate,"active"))
        except BaseException as error:
            try:
                require(not any(os.path.lexists(item) for item in (path,link) if item not in created),
                        "destino parcial exige revisao")
                for item in created:
                    if item==link:check_link(link,path)
                    else:check_file(path,data)
                for item in reversed(created):
                    item.unlink();sync_directory(item.parent)
                syntax()
                if reload_attempted:
                    reload_nginx();probe_previous()
                if commit_attempted:restore_reserved(candidate)
                journal(marker,record_for(target,candidate,"rolled_back"))
            except BaseException as rollback:
                journal(marker,record_for(target,candidate,"review"))
                raise TransactionError("HTTP Python exige revisao") from rollback
            raise TransactionError("HTTP Python recusado; configuracao restaurada") from error
    return candidate
