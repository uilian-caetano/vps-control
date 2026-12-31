"""Confirmed optional packages. Do not enable distribution services."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prepare_host import APT, ENV, changes, require, run
from site_mariadb_prepared import RECEIPT,issue_after_fresh,verify_prepared
from site_hosting_transaction import directory,sync_directory
from site_dependency_maintenance import no_service_start,POLICY

OPTIONAL = {
    "python": (("python3-venv", "gunicorn", "uvicorn"), ("gunicorn.service", "gunicorn.socket"), ()),
    "certbot": (("certbot",), ("certbot.service", "certbot.timer"), ("/etc/letsencrypt",)),
    "mariadb": (("mariadb-server", "php8.4-mysql"), ("mariadb.service", "mariadb.socket"),
                ("/var/lib/mysql", "/etc/mysql/mariadb.conf.d")),
    "redis": (("redis-server",), ("redis-server.service",), ("/etc/redis", "/var/lib/redis")),
}
BASE = {"painel", "nginx", "php-fpm", "agente", "sqlite"}


def resolve(plan):
    require(not plan["bloqueios"], "plano bloqueado")
    selected = set(plan["selecao"]) - BASE
    require(selected <= OPTIONAL.keys(), "componente sem instalador disponível")
    packages, units, paths = [], [], []
    for name in sorted(selected):
        pkgs, services, targets = OPTIONAL[name]
        packages.extend(pkgs)
        units.extend(services)
        paths.extend(targets)
    return packages, units, paths


def review(mode, choices):
    result = subprocess.run(["/usr/bin/php8.4", HERE.parents[1]/"src/bin/capacity.php",
                             mode, *choices], text=True, capture_output=True, timeout=15,
                            env=dict(ENV, VPS_PLAN_JSON="1"))
    if result.returncode:
        print(result.stdout)
        raise RuntimeError("plano de capacidade recusado")
    plan = json.loads(result.stdout)
    packages, units, paths = resolve(plan)
    if "mariadb-server" in packages:require(not os.path.lexists(RECEIPT),"recibo MariaDB anterior exige revisão")
    if packages:require(not os.path.lexists(POLICY),"policy-rc.d existente exige revisão")
    for path in paths:
        require(not os.path.lexists(path), "destino existente " + path)
    for unit in units:
        state = run("/usr/bin/systemctl", "show", "-p", "LoadState", "--value", unit).strip()
        require(state == "not-found", "unidade já existente " + unit)
    planned = changes(run(*APT, "-s", "install", *packages)) if packages else []
    names = {name.split(":")[0] for name, _ in planned}
    require(set(packages) <= names, "pacote opcional já presente, revisar integração")
    signature = {key: plan[key] for key in ("perfil", "selecao", "excluidos", "ramEstimada",
                                           "discoEstimado", "reservaMiB", "componentes")}
    return plan, (signature, packages, units, planned)


def main():
    require(os.geteuid() == 0 and sys.stdin.isatty(), "requer terminal root")
    mode, *choices = sys.argv[1:]
    require(mode in ("2", "3", "4", "5") and (mode == "4" or not choices), "modo inválido")
    require(all(name in OPTIONAL for name in choices), "seleção indisponível")
    for path in ("/opt/vps-control-panel", "/etc/vps-control-panel", "/var/lib/vps-control-panel"):
        require(not os.path.lexists(path), "painel existente ou parcial")
    from panel_release import stage
    from install_panel_dev import preflight
    preflight()
    with tempfile.TemporaryDirectory(dir="/run", prefix="vps-package-") as temp:
        stage(HERE.parents[1], Path(temp))
    plan, proposal = review(mode, choices)
    _, packages, units, planned = proposal
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    print("Painel em 127.0.0.1:18443, admin-vps, inventário, timers e serviços do painel.")
    print("Backup SQLite diário local com retenção de sete cópias. Guarde backup.key e a chave MFA separadamente.")
    print("Pacotes adicionais", planned)
    print("Unidades opcionais bloqueadas até configuração separada", units)
    print("Recuperação dos pacotes por snapshot. O painel não removerá pacotes após falha.")
    require(input("Com snapshot disponível, digite INSTALAR para confirmar: ") == "INSTALAR", "cancelado")
    preflight()
    require(review(mode, choices)[1] == proposal, "plano alterado")
    if not packages:
        return
    exact=[name+"="+version for name,version in planned]
    require(changes(run(*APT,"-s","install",*exact))==planned,"plano APT com versões exatas mudou")
    require(not os.path.lexists(POLICY),"policy-rc.d existente exige revisão")
    backup = Path(tempfile.mkdtemp(prefix="vps-control-components-", dir="/var/backups"))
    print("Manifesto e log", backup, flush=True)
    (backup/"plan.json").write_text(json.dumps(proposal))
    (backup/"packages.txt").write_text(run("/usr/bin/dpkg-query", "-W"))
    for unit in units:
        (Path("/etc/systemd/system")/unit).symlink_to("/dev/null")
    run("/usr/bin/systemctl", "daemon-reload")
    with no_service_start():
        with (backup/"apt.log").open("x") as log:
            result = subprocess.run([*APT, "-y", "install", *exact], stdout=log, stderr=subprocess.STDOUT, env=ENV)
    require(not result.returncode, "APT interrompido. Consulte apt.log e preserve o snapshot.")
    for unit in units:
        require(run("/usr/bin/systemctl", "show", "-p", "LoadState", "--value", unit).strip()
                == "masked", "máscara divergente")
    for package in packages:
        require(run("/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}", package) == "installed",
                "pacote ausente " + package)
    if "mariadb-server" in packages:
        directory(RECEIPT.parent.parent)
        if not os.path.lexists(RECEIPT.parent):
            RECEIPT.parent.mkdir(mode=0o755);RECEIPT.parent.chmod(0o755);sync_directory(RECEIPT.parent.parent)
        directory(RECEIPT.parent)
        issue_after_fresh(RECEIPT,fresh_before=True,planned=planned)
        require(verify_prepared(RECEIPT) is True,"recibo MariaDB não comprovado")
    run("/usr/bin/php8.4", HERE.parents[1]/"src/bin/capacity.php", "2")
    (backup/"installed.json").write_text(json.dumps(packages))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"FALHA: {error}") from None
