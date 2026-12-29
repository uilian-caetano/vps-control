"""Bind or reserve an isolated site account from a validated inventory draft.

The root operation never receives a domain from the caller. It reads the
private inventory, verifies the provisioner's manifest under its lock, then
lets the unprivileged panel account update only that matching draft.
"""

import argparse
from contextlib import closing
import os
from pathlib import Path
import pwd
import sqlite3
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from provision_site_account import install, manifest_path, read_manifest, state_lock, verify
from site_specs import SiteSpec, domain_name


PANEL = "vps-control-panel"
DATABASE = Path("/var/lib/vps-control-panel/panel.sqlite3")
APPLICATION_ID = 0x56505343


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def safe_database(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
            info.st_uid == pwd.getpwnam(PANEL).pw_uid and
            stat.S_IMODE(info.st_mode) == 0o600, "SQLite privado inseguro")


def connect(path, readonly):
    mode = "ro" if readonly else "rw"
    db = sqlite3.connect(f"file:{path}?mode={mode}", uri=True, timeout=5)
    db.execute("PRAGMA foreign_keys=ON")
    require(db.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID and
            db.execute("PRAGMA user_version").fetchone()[0] in (5,6) and
            db.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "esquema ou integridade do SQLite divergente")
    return db


def validate_domains(db, site):
    domains = db.execute("SELECT domain FROM site_domains WHERE site_id = "
                         "(SELECT id FROM sites WHERE slug = ?) LIMIT 101", (site.slug,)).fetchall()
    require(1 <= len(domains) <= 100, "quantidade de domínios inválida")
    names = [domain_name(item[0], local=site.local) for item in domains]
    require(len(names) == len(set(names)) and site.domain in names, "domínios divergentes")


def draft(path, slug, *, allow_public=False):
    with closing(connect(path, True)) as db:
        row = db.execute("SELECT primary_domain, local_only, state FROM sites WHERE slug = ?", (slug,)).fetchone()
        require(row is not None and row[1] in (0, 1) and (row[1] == 1 or allow_public)
                and row[2] in ("draft", "reserved"),
                "rascunho ausente ou estado divergente")
        domain = row[0]
        require(db.execute("SELECT COUNT(*) FROM site_domains WHERE site_id = "
                           "(SELECT id FROM sites WHERE slug = ?) AND domain = ?",
                           (slug, domain)).fetchone()[0] == 1, "domínio principal não associado")
        site = SiteSpec(slug, domain, local=bool(row[1]))
        if allow_public:
            validate_domains(db, site)
        return site, row[2]


def commit(path, slug, domain, *, local=True):
    require(os.geteuid() == pwd.getpwnam(PANEL).pw_uid, "conta do painel necessária")
    site = SiteSpec(slug, domain, local=local)
    safe_database(path)
    with closing(connect(path, False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute("UPDATE sites SET state = 'reserved' WHERE slug = ? AND primary_domain = ? "
                                "AND local_only = ? AND state = 'draft' AND EXISTS "
                                "(SELECT 1 FROM site_domains WHERE site_id = sites.id AND domain = ?)",
                                (slug, domain, int(local), domain))
            require(cursor.rowcount == 1, "rascunho mudou durante a associação")
            validate_domains(db, site)


def bind(path, slug):
    require(os.geteuid() == 0, "requer root")
    SiteSpec(slug, "probe.test", local=True)
    safe_database(path)
    fd = state_lock()
    try:
        site, state = draft(path, slug)
        record = read_manifest(manifest_path(slug))
        verify(site, record)
        require(state == "draft", "site já associado")
        subprocess.run(["/usr/sbin/runuser", "-u", PANEL, "--", "/usr/bin/python3", "-I", "-B",
                        str(Path(__file__).resolve()), "commit", str(path), slug, site.domain],
                       check=True, timeout=20)
        _, current_state = draft(path, slug)
        require(current_state == "reserved", "associação não persistida")
    finally:
        os.close(fd)
    print("RESULTADO: rascunho associado à conta verificada; serviços não alterados.")


def reserve(path, slug):
    """Reserve a local or public draft without changing DNS, Nginx or services.

    Operators invoke this explicitly as root. The database determines the
    validated domain, never a command-line input. The lock serializes account
    creation and binding. A verified account left by an interrupted operation
    can be reused; unknown or partially provisioned accounts fail closed.
    """
    require(os.geteuid() == 0, "requer root")
    SiteSpec(slug, "probe.test", local=True)
    safe_database(path)
    fd = state_lock()
    try:
        site, state = draft(path, slug, allow_public=True)
        manifest = manifest_path(slug)
        if not os.path.lexists(manifest):
            require(state == "draft", "reserva sem manifesto; revisão necessária")
            install(site)
        verify(site, read_manifest(manifest))
        if state == "draft":
            action = "commit" if site.local else "commit-public"
            subprocess.run(["/usr/sbin/runuser", "-u", PANEL, "--", "/usr/bin/python3", "-I", "-B",
                            str(Path(__file__).resolve()), action, str(path), slug, site.domain],
                           check=True, timeout=20)
        current, current_state = draft(path, slug, allow_public=True)
        require(current == site and current_state == "reserved", "associação não persistiu")
        verify(current, read_manifest(manifest))
    finally:
        os.close(fd)
    print("RESULTADO: conta isolada e rascunho reservado; DNS, Nginx e serviços preservados.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("bind", "reserve", "commit", "commit-public"))
    parser.add_argument("slug_or_database")
    parser.add_argument("slug", nargs="?")
    parser.add_argument("domain", nargs="?")
    parser.add_argument("--database", type=Path, default=DATABASE)
    args = parser.parse_args()
    if args.action in ("bind", "reserve"):
        require(args.slug is None and args.domain is None, "argumentos inesperados")
        (bind if args.action == "bind" else reserve)(args.database, args.slug_or_database)
    else:
        require(args.slug is not None and args.domain is not None, "argumentos incompletos")
        commit(Path(args.slug_or_database), args.slug, args.domain, local=args.action == "commit")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(f"FALHA: {error}")
