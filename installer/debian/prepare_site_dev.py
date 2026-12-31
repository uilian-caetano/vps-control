"""Prepare one synthetic DEV inventory site for the already reserved account."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import pwd
import sqlite3
import stat
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bind_site_inventory as bridge
from provision_site_account import manifest_path, read_manifest, state_lock, verify
from site_specs import SiteSpec

SITE = SiteSpec("fase4a", "fase4a.test", local=True)
BACKUP = Path("/var/backups/vps-control-site-bind-000033")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def child(action):
    subprocess.run(["/usr/sbin/runuser", "-u", bridge.PANEL, "--", "/usr/bin/python3", "-I", "-B",
                    str(Path(__file__).resolve()), action], check=True, timeout=20)


def backup():
    require(not os.path.lexists(BACKUP), "backup já existe")
    BACKUP.mkdir(mode=0o700)
    BACKUP.chmod(0o700)
    target = BACKUP / "panel.sqlite3"
    with closing(sqlite3.connect("file:" + str(bridge.DATABASE) + "?mode=ro", uri=True, timeout=5)) as source:
        with closing(sqlite3.connect(target, timeout=5)) as saved:
            source.backup(saved)
            require(saved.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "backup inválido")
    target.chmod(0o600)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest = BACKUP / "manifest.json"
    manifest.write_text(json.dumps({"slug": SITE.slug, "domain": SITE.domain, "database_sha256": digest}),
                        encoding="utf-8")
    manifest.chmod(0o600)


def verify_backup():
    info = BACKUP.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
            "backup inseguro")
    manifest = BACKUP / "manifest.json"
    info = manifest.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600,
            "manifesto inseguro")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    require(set(data) == {"slug", "domain", "database_sha256"} and
            data["slug"] == SITE.slug and data["domain"] == SITE.domain,
            "manifesto divergente")
    saved = BACKUP / "panel.sqlite3"
    info = saved.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600 and
            hashlib.sha256(saved.read_bytes()).hexdigest() == data["database_sha256"],
            "backup alterado")


def seed():
    require(os.geteuid() == pwd.getpwnam(bridge.PANEL).pw_uid, "conta do painel necessária")
    bridge.safe_database(bridge.DATABASE)
    with closing(bridge.connect(bridge.DATABASE, False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            admin = db.execute("SELECT id FROM administrators ORDER BY id").fetchall()
            require(len(admin) == 1, "quantidade de administradores inesperada")
            row = db.execute("SELECT primary_domain,local_only,state FROM sites WHERE slug=?",
                             (SITE.slug,)).fetchone()
            if row is None:
                now = int(time.time())
                db.execute("INSERT INTO sites (slug,primary_domain,php_version,local_only,state,created_by,created_at) "
                           "VALUES (?,?,?,?,?,?,?)", (SITE.slug, SITE.domain, "8.4", 1, "draft", admin[0][0], now))
                site_id = db.execute("SELECT id FROM sites WHERE slug=?", (SITE.slug,)).fetchone()[0]
                db.execute("INSERT INTO site_domains (site_id,domain,created_at) VALUES (?,?,?)",
                           (site_id, SITE.domain, now))
            else:
                require(row == (SITE.domain, 1, "draft"), "rascunho divergente")


def release():
    require(os.geteuid() == pwd.getpwnam(bridge.PANEL).pw_uid, "conta do painel necessária")
    bridge.safe_database(bridge.DATABASE)
    with closing(bridge.connect(bridge.DATABASE, False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute("UPDATE sites SET state='draft' WHERE slug=? AND primary_domain=? "
                                "AND local_only=1 AND state='reserved'", (SITE.slug, SITE.domain))
            require(cursor.rowcount == 1, "reserva mudou ou site já ativo")


def transition(previous, current):
    require(os.geteuid() == pwd.getpwnam(bridge.PANEL).pw_uid, "conta do painel necessária")
    bridge.safe_database(bridge.DATABASE)
    with closing(bridge.connect(bridge.DATABASE, False)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute("UPDATE sites SET state=? WHERE slug=? AND primary_domain=? "
                                "AND local_only=1 AND state=?", (current, SITE.slug, SITE.domain, previous))
            require(cursor.rowcount == 1, "estado do site mudou durante a ativação")


def account():
    fd = state_lock()
    try:
        verify(SITE, read_manifest(manifest_path(SITE.slug)))
    finally:
        os.close(fd)


def prepare():
    require(os.geteuid() == 0, "requer root")
    bridge.safe_database(bridge.DATABASE)
    account()
    if _site_exists():
        require(bridge.draft(bridge.DATABASE, SITE.slug)[1] == "draft",
                "estado do inventário inesperado")
    if os.path.lexists(BACKUP):
        verify_backup()
    else:
        backup()
    child("seed")
    bridge.bind(bridge.DATABASE, SITE.slug)
    require(bridge.draft(bridge.DATABASE, SITE.slug)[1] == "reserved", "associação não persistida")
    print("RESULTADO: rascunho DEV associado à conta existente; backup privado criado; serviços preservados.")


def _site_exists():
    with closing(bridge.connect(bridge.DATABASE, True)) as db:
        return db.execute("SELECT 1 FROM sites WHERE slug=?", (SITE.slug,)).fetchone() is not None


def rollback():
    require(os.geteuid() == 0, "requer root")
    verify_backup()
    for path in ("/etc/nginx/sites-enabled/vps-site-fase4a.conf",
                 "/etc/php/8.4/fpm/pool.d/vps-site-fase4a.conf"):
        require(not os.path.lexists(path), "runtime ativo; desative-o primeiro")
    require(bridge.draft(bridge.DATABASE, SITE.slug)[1] == "reserved", "estado inesperado")
    child("release")
    require(bridge.draft(bridge.DATABASE, SITE.slug)[1] == "draft", "rollback não persistiu")
    print("RESULTADO: rascunho DEV voltou a draft; registro, conta e backup preservados.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "rollback", "seed", "release", "activate", "deactivate"))
    action = parser.parse_args().action
    if action == "prepare":
        prepare()
    elif action == "rollback":
        rollback()
    elif action == "seed":
        seed()
    elif action == "release":
        release()
    elif action == "activate":
        transition("reserved", "active")
    else:
        transition("active", "reserved")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, RuntimeError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(f"FALHA: {error}")
