"""Dry-run two system accounts without writing to the real identity database."""
import grp
import hashlib
from pathlib import Path
import pwd
import secrets
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_accounts import sysusers_line  # noqa: E402
from site_specs import SiteSpec  # noqa: E402


def digest(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main() -> None:
    names = ("smokea-" + secrets.token_hex(3), "smokeb-" + secrets.token_hex(3))
    sites = tuple(SiteSpec(name, name + ".test", local=True) for name in names)
    for site in sites:
        for lookup in (pwd.getpwnam, grp.getgrnam):
            try:
                lookup(site.user)
            except KeyError:
                pass
            else:
                raise SystemExit("FALHA: identidade temporária já existe")
    before = {path: digest(path) for path in ("/etc/passwd", "/etc/group")}
    with tempfile.TemporaryDirectory(prefix="vps-site-users-") as temp:
        config = Path(temp) / "sites.conf"
        config.write_text("".join(sysusers_line(site) for site in sites), encoding="utf-8")
        config.chmod(0o600)
        result = subprocess.run(
            ["/usr/bin/systemd-sysusers", "--dry-run", str(config)],
            capture_output=True, text=True, timeout=15, check=False,
        )
        if result.returncode:
            raise SystemExit("FALHA: sysusers dry-run: " + result.stderr[-1000:])
    after = {path: digest(path) for path in before}
    if before != after:
        raise SystemExit("FALHA: banco de identidades do host foi alterado")
    for site in sites:
        try:
            pwd.getpwnam(site.user)
        except KeyError:
            pass
        else:
            raise SystemExit("FALHA: conta foi criada no host")
    print("OK duas contas de serviço distintas em dry-run; passwd e group preservados.")


if __name__ == "__main__":
    main()
