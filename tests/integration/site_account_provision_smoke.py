"""Exercise real site identities only inside a disposable Debian CI container."""
from pathlib import Path
import grp
import os
import pwd
import secrets
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
MANAGER = ROOT / "installer/debian/provision_site_account.py"


def call(*args: str) -> None:
    subprocess.run(["/usr/bin/python3", "-I", "-B", str(MANAGER), *args],
                   check=True, timeout=30)


def main() -> None:
    if os.geteuid() != 0 or os.environ.get("VPS_CONTROL_CI_DISPOSABLE") != "1":
        raise SystemExit("Este ensaio requer o container Debian descartável do CI")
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
    call("rollback", first)
    if directory.exists() or pwd.getpwnam("vps-site-" + first).pw_uid != info.pw_uid:
        raise SystemExit("Rollback não preservou a reserva de UID")
    call("verify", names[1])
    call("rollback", names[1])
    print("RESULTADO: duas contas reais isoladas no container, rollback e UIDs reservados.")


if __name__ == "__main__":
    main()
