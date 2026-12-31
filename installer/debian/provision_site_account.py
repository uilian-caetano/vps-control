"""Reserve a Debian site identity and private directories, without enabling a site.

Rollback removes only empty directories. The system UID/GID stay reserved so no
future account can inherit access to files that might exist outside this tree.
"""

import fcntl
import grp
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_accounts import directories, sysusers_line
from site_specs import SiteSpec


STATE = Path("/var/lib/vps-control-sites")
LOCK = STATE / ".lock"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def existing(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def directory(path: Path, uid: int, gid: int, mode: int, *, create: bool) -> bool:
    info = existing(path)
    if info is None:
        require(create, f"Diretório ausente: {path}")
        path.mkdir(mode=mode)
        try:
            os.chown(path, uid, gid, follow_symlinks=False)
            path.chmod(mode)
        except BaseException:
            path.rmdir()
            raise
        info = path.lstat()
        created = True
    else:
        created = False
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == uid and info.st_gid == gid
            and stat.S_IMODE(info.st_mode) == mode, f"Diretório divergente: {path}")
    return created


def state_lock():
    require(os.geteuid() == 0, "Requer root")
    if existing(STATE) is None:
        STATE.mkdir(mode=0o700)
    directory(STATE, 0, 0, 0o700, create=False)
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(LOCK, flags, 0o600)
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
            "Trava insegura")
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def manifest_path(slug: str) -> Path:
    return STATE / (slug + ".json")


def read_manifest(path: Path) -> dict:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
            "Manifesto inseguro")
    data = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(data, dict) and set(data) == {"slug", "domain", "status", "uid", "gid"},
            "Manifesto inválido")
    SiteSpec(data["slug"], data["domain"], local=True)
    require(data["status"] in {"creating", "active", "reserved", "needs_review", "retired"},
            "Estado inválido")
    return data


def write_manifest(path: Path, data: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STATE,
                                     prefix=".manifest-", delete=False) as output:
        candidate = Path(output.name)
        try:
            os.fchmod(output.fileno(), 0o600)
            json.dump(data, output, sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        except BaseException:
            candidate.unlink(missing_ok=True)
            raise
    os.replace(candidate, path)
    fd = os.open(STATE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def identity(site: SiteSpec, expected: dict | None = None) -> tuple[int, int]:
    user = pwd.getpwnam(site.user)
    group = grp.getgrnam(site.user)
    require(user.pw_uid > 0 and group.gr_gid > 0 and user.pw_gid == group.gr_gid
            and user.pw_dir == "/nonexistent" and user.pw_shell == "/usr/sbin/nologin"
            and user.pw_uid != pwd.getpwnam("vps-control-panel").pw_uid,
            "Identidade do site divergente")
    if expected is not None:
        require((user.pw_uid, group.gr_gid) == (expected["uid"], expected["gid"]),
                "UID ou GID alterado")
    return user.pw_uid, group.gr_gid


def ensure_parents() -> None:
    for item in directories(SiteSpec("probe", "probe.test", local=True))[:2]:
        directory(Path(item.path), 0, 0, item.mode, create=True)


def site_paths(site: SiteSpec) -> tuple[Path, Path]:
    entries = directories(site)
    return Path(entries[2].path), Path(entries[3].path)


def verify(site: SiteSpec, record: dict) -> None:
    require(record["slug"] == site.slug and record["domain"] == site.domain,
            "Site divergente")
    uid, _ = identity(site, record)
    www_gid = grp.getgrnam("www-data").gr_gid
    for item in directories(site)[:2]:
        directory(Path(item.path), 0, 0, item.mode, create=False)
    for path in site_paths(site):
        directory(path, uid, www_gid, 0o750, create=False)
    require(record["status"] == "active", "Site não ativo")


def install(site: SiteSpec) -> None:
    path = manifest_path(site.slug)
    require(existing(path) is None, "Identificador já reservado")
    for other in STATE.glob("*.json"):
        previous=read_manifest(other)
        require(previous["domain"] != site.domain or previous["status"]=="retired", "Domínio já reservado")
    for lookup in (pwd.getpwnam, grp.getgrnam):
        try:
            lookup(site.user)
        except KeyError:
            pass
        else:
            raise RuntimeError("Identidade existente")
    grp.getgrnam("www-data")
    ensure_parents()
    require(all(existing(p) is None for p in site_paths(site)), "Diretório do site ocupado")
    record = {"slug": site.slug, "domain": site.domain,
              "status": "creating", "uid": None, "gid": None}
    write_manifest(path, record)
    created = []
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STATE,
                                         prefix=".sysusers-", delete=False) as output:
            definition = Path(output.name)
            output.write(sysusers_line(site))
        try:
            definition.chmod(0o600)
            subprocess.run(["/usr/bin/systemd-sysusers", "--dry-run", str(definition)],
                           check=True, timeout=15, capture_output=True)
            subprocess.run(["/usr/bin/systemd-sysusers", str(definition)],
                           check=True, timeout=15, capture_output=True)
        finally:
            definition.unlink(missing_ok=True)
        uid, gid = identity(site)
        record.update(uid=uid, gid=gid, status="reserved")
        write_manifest(path, record)
        www_gid = grp.getgrnam("www-data").gr_gid
        for target in site_paths(site):
            directory(target, uid, www_gid, 0o750, create=True)
            created.append(target)
        record["status"] = "active"
        write_manifest(path, record)
        verify(site, record)
    except BaseException:
        cleanup_failed = False
        for target in reversed(created):
            try:
                target.rmdir()
            except OSError:
                cleanup_failed = True
        record["status"] = ("needs_review" if record["status"] == "creating"
                            or cleanup_failed else "reserved")
        write_manifest(path, record)
        raise
    print(f"OK conta {site.user} e diretórios dedicados; nenhum serviço foi alterado.")


def rollback(site: SiteSpec, record: dict) -> None:
    verify(site, record)
    root, public = site_paths(site)
    require(not any(public.iterdir()) and list(root.iterdir()) == [public],
            "Site contém arquivos; rollback recusado")
    record["status"] = "needs_review"
    write_manifest(manifest_path(site.slug), record)
    public.rmdir()
    root.rmdir()
    record["status"] = "reserved"
    write_manifest(manifest_path(site.slug), record)
    print("OK diretórios vazios removidos; UID/GID e reserva preservados.")


def reactivate(site: SiteSpec, record: dict) -> None:
    require(record["slug"] == site.slug and record["domain"] == site.domain
            and record["status"] == "reserved", "Reserva divergente")
    uid, _ = identity(site, record)
    for item in directories(site)[:2]:
        directory(Path(item.path), 0, 0, item.mode, create=False)
    require(all(existing(p) is None for p in site_paths(site)), "Diretório do site ocupado")
    www_gid = grp.getgrnam("www-data").gr_gid
    created = []
    try:
        for target in site_paths(site):
            directory(target, uid, www_gid, 0o750, create=True)
            created.append(target)
        record["status"] = "active"
        write_manifest(manifest_path(site.slug), record)
        verify(site, record)
    except BaseException:
        cleanup_failed = False
        for target in reversed(created):
            try:
                target.rmdir()
            except OSError:
                cleanup_failed = True
        record["status"] = "needs_review" if cleanup_failed else "reserved"
        write_manifest(manifest_path(site.slug), record)
        raise
    print("OK diretórios reativados com o UID/GID reservado; nenhum serviço foi alterado.")


def main() -> None:
    require(len(sys.argv) in (3, 4), "Uso: install SLUG DOMAIN | verify SLUG | rollback SLUG | reactivate SLUG")
    action, slug = sys.argv[1:3]
    require(action in {"install", "verify", "rollback", "reactivate"}, "Ação inválida")
    if action == "install":
        require(len(sys.argv) == 4, "Domínio obrigatório")
        site = SiteSpec(slug, sys.argv[3], local=True)
    else:
        require(len(sys.argv) == 3, "Argumentos inesperados")
        SiteSpec(slug, "probe.test", local=True)
    fd = state_lock()
    try:
        if action == "install":
            install(site)
        else:
            record = read_manifest(manifest_path(slug))
            site = SiteSpec(slug, record["domain"], local=True)
            if action == "verify":
                verify(site, record)
            elif action == "rollback":
                rollback(site, record)
            else:
                reactivate(site, record)
            if action == "verify":
                print("OK conta e diretórios verificados.")
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"FALHA: {error}")
