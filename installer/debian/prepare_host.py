"""Prepare Debian packages on a fresh host without starting distribution web units."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PACKAGES = ("ca-certificates", "openssl", "php8.4-cli", "php8.4-sqlite3", "php8.4-fpm",
            "nginx", "sqlite3", "iproute2", "util-linux", "python3")
UNITS = ("nginx.service", "php8.4-fpm.service")
APT = ("/usr/bin/apt-get", "--no-remove", "--no-install-recommends", "--no-upgrade")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "DEBIAN_FRONTEND": "noninteractive"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args):
    return subprocess.run(args, env=ENV, check=True, text=True, capture_output=True, timeout=60).stdout


def changes(output):
    planned = []
    for line in output.splitlines():
        require(not line.startswith(("Remv ", "Purg ")), "remoção proibida")
        if line.startswith("Inst "):
            parts = line.split()
            require(len(parts) >= 4 and parts[2].startswith("("), "alteração de pacote existente")
            name = parts[1].split(":")[0]
            require(not name.startswith(("openssh-", "apache2", "exim4", "postfix", "nftables", "ufw")),
                    "dependência fora do escopo")
            planned.append((parts[1], parts[2][1:]))
    return sorted(planned)


def plan():
    require(not run("/usr/bin/dpkg", "--audit").strip(), "dpkg possui pendências")
    result = changes(run(*APT, "-s", "install", *PACKAGES))
    for name, path in (("nginx", "/etc/nginx"), ("php8.4-fpm", "/etc/php/8.4/fpm")):
        if any(pkg.split(":")[0] == name for pkg, _ in result):
            require(not os.path.lexists(path), f"configuração existente em {path}")
            unit = name + ".service"
            state = run("/usr/bin/systemctl", "show", "-p", "LoadState", "--value", unit).strip()
            require(state == "not-found", "unidade já existente " + unit)
    return result


def mask_new(planned, directory):
    for unit in UNITS:
        if any(pkg.split(":")[0] == unit[:-8] for pkg, _ in planned):
            (directory / unit).symlink_to("/dev/null")


def main():
    require(os.geteuid() == 0 and sys.stdin.isatty(), "requer terminal administrativo")
    require(Path("/proc/1/comm").read_text().strip() == "systemd", "systemd necessário")
    source = Path(__file__).resolve().parent
    subprocess.run(["/bin/sh", source / "preflight.sh", "--inspect"], check=True, env=ENV)
    for path in ("/etc/vps-control-panel", "/opt/vps-control-panel", "/var/lib/vps-control-panel"):
        require(not os.path.lexists(path), "painel já existente")
    require(not run("/usr/bin/ss", "-H", "-lnt", "sport = :18443").strip(), "porta do painel ocupada")
    planned = plan()
    for name, version in planned:
        print(name, version)
    print("Instalar dependências e agente. Unidades padrão novas de nginx e php8.4-fpm ficarão mascaradas.")
    print("Recuperação dos pacotes pelo snapshot do provedor. Nenhum painel será ativado nesta operação.")
    require(input("Com snapshot disponível, digite PREPARAR para continuar: ") == "PREPARAR", "cancelado")
    require(plan() == planned, "plano APT mudou")
    backup = Path(tempfile.mkdtemp(prefix="vps-control-prep-", dir="/var/backups"))
    print("Registro privado", backup, flush=True)
    (backup / "plan.json").write_text(json.dumps(planned))
    (backup / "packages.txt").write_text(run("/usr/bin/dpkg-query", "-W"))
    if planned:
        require(plan() == planned, "dependências alteradas durante preparação")
        mask_new(planned, Path("/etc/systemd/system"))
        run("/usr/bin/systemctl", "daemon-reload")
        with (backup / "apt.log").open("x") as log:
            result = subprocess.run([*APT, "-y", "install", *PACKAGES], env=ENV,
                                    stdout=log, stderr=subprocess.STDOUT)
        require(not result.returncode, "APT interrompido, confira apt.log. Máscaras preservadas.")
        for unit in UNITS:
            if any(pkg.split(":")[0] == unit[:-8] for pkg, _ in planned):
                require(run("/usr/bin/systemctl", "show", "-p", "LoadState", "--value", unit).strip()
                        == "masked", "máscara não preservada")
    require(not plan(), "instalação de dependências incompleta")
    for pkg in PACKAGES:
        status = run("/usr/bin/dpkg-query", "-W", "-f=" + "$" + "{db:Status-Status}", pkg)
        require(status == "installed", "pacote ausente " + pkg)
    subprocess.run(["/usr/bin/python3", "-I", "-B", source / "manage_agent.py", "install"], check=True, env=ENV)
    print("Base e agente preparados. Execute --install para analisar a instalação do painel.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"FALHA: {error}") from None
