"""Guarded initial public HTTP activation transaction.

Only a trusted adapter may supply the root, private journal and hooks. It must
independently verify the account/inventory, DNS and service collision checks,
and hold the panel maintenance lock. This module never invokes system commands.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

from site_hosting_plan import plan


class TransactionError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise TransactionError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def directory(path, *, private=False):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode), "diretorio invalido")
    if os.name == "posix":
        require(info.st_uid == os.geteuid() and not stat.S_IMODE(info.st_mode) & 0o022
                and (not private or not stat.S_IMODE(info.st_mode) & 0o077),
                "diretorio inseguro")


def parents(base, target):
    directory(base)
    current = base
    for name in target.relative_to(base).parts[:-1]:
        current = current / name
        directory(current)


def create(path, data, mode):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb", closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(fd)


def check_file(path, expected):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o644
            and info.st_size == len(expected) and digest(path.read_bytes()) == digest(expected),
            "configuracao alterada; revisao necessaria")


def check_link(path, target):
    require(path.is_symlink() and os.readlink(path) == str(target),
            "vinculo Nginx alterado; revisao necessaria")


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def journal(path, record, *, initial=False):
    if initial:
        create(path, (json.dumps(record, sort_keys=True) + "\n").encode(), 0o600)
    else:
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600,
                "diario inseguro")
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".hosting-", delete=False) as output:
            temporary = Path(output.name)
            try:
                os.fchmod(output.fileno(), 0o600)
                output.write((json.dumps(record, sort_keys=True) + "\n").encode())
                output.flush()
                os.fsync(output.fileno())
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
        try:
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    sync_directory(path.parent)


@contextmanager
def lock(state):
    import fcntl
    fd = os.open(state / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
                info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600,
                "trava insegura")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def activate(site, domains, expected_ips, dns_by_domain, occupied_domains, *,
             base, state, preflight, syntax, reload_services, probe,
             mark_active, restore_reserved, probe_previous, workers=2,private_logs=False):
    """Create only new configuration files, then verify and commit inventory.

    The journal prevents repeating an interrupted mutation. A failed rollback
    leaves the journal marked review, and never removes altered files. Site
    contents, DNS, certificate material and unrelated configurations are untouched.
    """
    candidate = plan(site, domains, expected_ips, dns_by_domain, occupied_domains, workers=workers,private_logs=private_logs)
    base, state = Path(base), Path(state)
    directory(state, private=True)
    files = {base / name: content.encode("ascii") for name, content in candidate["files"].items()}
    nginx = base / "etc/nginx/sites-available" / ("vps-site-" + site.slug + ".conf")
    enabled = base / "etc/nginx/sites-enabled" / nginx.name
    for path in [*files, enabled]:
        parents(base, path)
    record_path = state / (site.slug + ".json")
    with lock(state):
        preflight(candidate)
        require(not os.path.lexists(record_path), "operacao anterior exige revisao")
        require(not any(os.path.lexists(path) for path in [*files, enabled]),
                "destino ocupado; nenhum arquivo alterado")
        record = {"slug": site.slug, "domains": candidate["domains"], "status": "preparing",
                  "files": {str(path.relative_to(base)): digest(data) for path, data in files.items()},
                  "enabled": str(enabled.relative_to(base))}
        journal(record_path, record, initial=True)
        created = []
        reload_attempted = commit_attempted = False
        try:
            for path, data in files.items():
                create(path, data, 0o644)
                created.append(path)
                sync_directory(path.parent)
            os.symlink(str(nginx), enabled)
            created.append(enabled)
            sync_directory(enabled.parent)
            syntax()
            reload_attempted = True
            reload_services()
            probe(candidate)
            for path, data in files.items():
                check_file(path, data)
            check_link(enabled, nginx)
            commit_attempted = True
            mark_active(candidate)
            record["status"] = "active"
            journal(record_path, record)
        except BaseException as error:
            try:
                # Verify all successful creations before removing any. If a
                # partially written destination remains, preserve it for review.
                for path in [*files, enabled]:
                    if path not in created and os.path.lexists(path):
                        raise TransactionError("destino inesperado; revisao necessaria")
                for path in created:
                    if path == enabled:
                        check_link(path, nginx)
                    else:
                        check_file(path, files[path])
                for path in reversed(created):
                    path.unlink()
                    sync_directory(path.parent)
                syntax()
                if reload_attempted:
                    reload_services()
                    probe_previous()
                if commit_attempted:
                    restore_reserved(candidate)
                record["status"] = "rolled_back"
                journal(record_path, record)
            except BaseException as rollback_error:
                record["status"] = "review"
                journal(record_path, record)
                raise TransactionError("ativacao e rollback falharam; revisao necessaria") from rollback_error
            raise TransactionError("ativacao recusada; configuracoes restauradas") from error
    return candidate
