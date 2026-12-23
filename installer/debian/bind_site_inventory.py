"""Bind a verified site account to one existing inventory draft on Debian DEV.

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
from provision_site_account import manifest_path, read_manifest, state_lock, verify
from site_specs import SiteSpec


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
            db.execute("PRAGMA user_version").fetchone()[0] == 5 and
            db.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "esquema ou integridade do SQLite divergente")
    return db


def draft(path, slug):
    with closing(connect(path, True)) as db:
        row = db.execute("SELECT primary_domain, local_only, state FROM sites WHERE slug = ?", (slug,)).fetchone()
        require(row is not None and row[1] == 1 and row[2] in ("draft", "reserved"),
                "rascunho local ausente ou estado divergente")
        domain = row[0]
        require(db.execute("SELECT COUNT(*) FROM site_domains WHERE site_id = "
                           "(SELECT id FROM sites WHERE slug = ?) AND domain = ?",
                           (slug, domain)).fetchone()[0] == 1, "domínio principal não associado")
        return SiteSpec(slug, domain, local=True), row[2]


def commit(path, slug, domain):
    require(os.geteuid() == pwd.getpwnam(PANEL).pw_uid, "conta do painel necessária")
    safe_database(path)
    with closing(connect(path, False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute("UPDATE sites SET state = 'reserved' WHERE slug = ? AND primary_domain = ? "
                                "AND local_only = 1 AND state = 'draft' AND EXISTS "
                                "(SELECT 1 FROM site_domains WHERE site_id = sites.id AND domain = ?)",
                                (slug, domain, domain))
            require(cursor.rowcount == 1, "rascunho mudou durante a associação")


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("bind", "commit"))
    parser.add_argument("slug_or_database")
    parser.add_argument("slug", nargs="?")
    parser.add_argument("domain", nargs="?")
    parser.add_argument("--database", type=Path, default=DATABASE)
    args = parser.parse_args()
    if args.action == "bind":
        require(args.slug is None and args.domain is None, "argumentos inesperados")
        bind(args.database, args.slug_or_database)
    else:
        require(args.slug is not None and args.domain is not None, "argumentos incompletos")
        commit(Path(args.slug_or_database), args.slug, args.domain)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(f"FALHA: {error}")
