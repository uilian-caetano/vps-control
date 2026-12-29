"""Exercise real site identities only inside a disposable Debian CI container."""
from pathlib import Path
import grp
import os
import pwd
import secrets
import sqlite3
import tempfile
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
MANAGER = ROOT / "installer/debian/provision_site_account.py"


def call(*args: str) -> None:
    subprocess.run(["/usr/bin/python3", "-I", "-B", str(MANAGER), *args],
                   check=True, timeout=30)


def public_inventory_reservation() -> None:
    """Real UID and inventory transition for a public draft, without networking."""
    panel = pwd.getpwnam("vps-control-panel")
    slug = "ci" + secrets.token_hex(4)
    domain = slug + ".example.com"
    with tempfile.TemporaryDirectory(prefix="vps-site-inventory-") as temp:
        private = Path(temp)
        os.chown(private, panel.pw_uid, panel.pw_gid)
        database = private / "panel.sqlite3"
        with sqlite3.connect(database) as db:
            db.execute("PRAGMA application_id=0x56505343")
            db.execute("PRAGMA user_version=5")
            db.execute("CREATE TABLE sites (id INTEGER PRIMARY KEY, slug TEXT, primary_domain TEXT, local_only INTEGER, state TEXT)")
            db.execute("CREATE TABLE site_domains (site_id INTEGER, domain TEXT)")
            db.execute("INSERT INTO sites VALUES (1, ?, ?, 0, 'draft')", (slug, domain))
            db.executemany("INSERT INTO site_domains VALUES (1, ?)", [(domain,), ("www." + domain,)])
        database.chmod(0o600)
        os.chown(database, panel.pw_uid, panel.pw_gid)
        command = ["/usr/bin/python3", "-I", "-B", str(MANAGER.with_name("bind_site_inventory.py")),
                   "reserve", slug, "--database", str(database)]
        subprocess.run(command, check=True, timeout=40)
        call("verify", slug)
        uid = pwd.getpwnam("vps-site-" + slug).pw_uid
        subprocess.run(command, check=True, timeout=40)
        assert pwd.getpwnam("vps-site-" + slug).pw_uid == uid
        with sqlite3.connect(database) as db:
            assert db.execute("SELECT state FROM sites").fetchone() == ("reserved",)
            assert db.execute("SELECT COUNT(*) FROM site_domains").fetchone() == (2,)
        assert not Path("/etc/nginx/sites-enabled/vps-site-" + slug + ".conf").exists()
        assert not Path("/etc/php/8.4/fpm/pool.d/vps-site-" + slug + ".conf").exists()
        call("rollback", slug)


def main() -> None:
    if os.geteuid() != 0 or os.environ.get("VPS_CONTROL_CI_DISPOSABLE") != "1":
        raise SystemExit("Este ensaio requer o container Debian descartável do CI")
    public_inventory_reservation()
    names = ["ci" + secrets.token_hex(4), "ci" + secrets.token_hex(4)]
    for name in names:
        call("install", name, name + ".test")
        call("verify", name)
    first = names[0]
    info = pwd.getpwnam("vps-site-" + first)
    directory = Path("/srv/vps-control/sites") / first
    if info.pw_uid == 0 or directory.stat().st_uid != info.pw_uid:
        raise SystemExit("UID do site incorreto")
    if directory.stat().st_gid != grp.getgrnam("www-data").gr_gid:
        raise SystemExit("Grupo de leitura incorreto")
    marker = directory / "public/keep.txt"
    marker.write_text("preserve", encoding="utf-8")
    denied = subprocess.run(["/usr/bin/python3", "-I", "-B", str(MANAGER),
                             "rollback", first], capture_output=True, timeout=30)
    if denied.returncode == 0 or marker.read_text(encoding="utf-8") != "preserve":
        raise SystemExit("Rollback não protegeu conteúdo existente")
    marker.unlink()
    call("rollback", first)
    if directory.exists() or pwd.getpwnam("vps-site-" + first).pw_uid != info.pw_uid:
        raise SystemExit("Rollback não preservou a reserva de UID")
    call("reactivate", first)
    call("verify", first)
    if directory.stat().st_uid != info.pw_uid:
        raise SystemExit("Reativação mudou o UID")
    call("verify", names[1])
    call("rollback", first)
    call("rollback", names[1])
    print("RESULTADO: duas contas reais isoladas no container, rollback, reativação e UIDs reservados.")


if __name__ == "__main__":
    main()
