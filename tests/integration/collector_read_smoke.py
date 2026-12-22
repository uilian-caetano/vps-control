"""Check the read-only metrics CLI against Debian, from a dedicated non-root account."""

import hashlib
import json
import os
from pathlib import Path
import pwd
import subprocess
import time


ROOT = Path(__file__).resolve().parents[2]
COLLECTOR = ROOT / "agent/src/collect_metrics.py"
ACCOUNT = "vps-control-panel"
MIB = 1024 * 1024


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*command, **options):
    return subprocess.check_output(command, text=True, timeout=10, **options)


def protected_state():
    files = {}
    for root in ("/etc/nginx", "/etc/php/8.4/fpm", "/etc/ssh", "/etc/vps-control", "/etc/vps-control-panel"):
        for path in Path(root).rglob("*"):
            # Permanent TLS and MFA key directories do not take part in this read-only check.
            if root == "/etc/vps-control-panel" and set(path.relative_to(root).parts) & {"tls", "mfa"}:
                continue
            if path.is_symlink():
                files[path] = os.readlink(path)
            elif path.is_file() and not path.name.startswith("ssh_host_"):
                with path.open("rb") as file:
                    files[path] = hashlib.file_digest(file, "sha256").hexdigest()
    units = ()
    if Path("/proc/1/comm").read_text().strip() == "systemd":
        units = run("systemctl", "show", "-p", "Id,ActiveState,UnitFileState,MainPID",
                    "nginx.service", "php8.4-fpm.service", "ssh.service", "vps-control-agent.socket",
                    "vps-control-panel-web.service", "vps-control-panel-fpm.service", "vps-control-audit-prune.timer")
    return files, units


def reference():
    memory = {}
    for row in Path("/proc/meminfo").read_text().splitlines():
        field, value = row.split(":", 1)
        if field in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            memory[field] = int(value.split()[0]) * 1024
    blocks = run("df", "-B1", "--output=size,used,avail", "/").splitlines()[-1].split()
    inodes = run("df", "--output=itotal,iavail", "/").splitlines()[-1].split()
    cpu = Path("/proc/stat").read_text().splitlines()[0].split()[1:9]
    return {
        "memory": memory,
        "blocks": tuple(map(int, blocks)),
        "inodes": None if inodes == ["-", "-"] else tuple(map(int, inodes)),
        "cpu": tuple(map(int, cpu)),
        "uptime": float(Path("/proc/uptime").read_text().split()[0]),
    }


def close_to(value, bounds, tolerance):
    return min(bounds) - tolerance <= value <= max(bounds) + tolerance


def verify_sample(sample, before, after):
    memory, swap = sample["memory"], sample["swap"]
    require(memory["total_bytes"] == before["memory"]["MemTotal"], "RAM total diverge de /proc/meminfo")
    require(swap["total_bytes"] == before["memory"]["SwapTotal"], "swap total diverge de /proc/meminfo")
    for data, key in ((memory, "MemAvailable"), (swap, "SwapFree")):
        require(close_to(data["available_bytes"], [ref["memory"][key] for ref in (before, after)], 32 * MIB),
                f"valor divergente para {key}")
        require(data["total_bytes"] == data["used_bytes"] + data["available_bytes"], "capacidade inconsistente")
    root = sample["root_filesystem"]
    require(root["total_bytes"] == before["blocks"][0], "capacidade da raiz diverge de df")
    for index, key in enumerate(("used_bytes", "available_bytes"), start=1):
        require(close_to(root[key], [ref["blocks"][index] for ref in (before, after)], 32 * MIB), f"df diverge em {key}")
    if before["inodes"] is not None and before["inodes"][0] > 0:
        require(root["inodes"]["total"] == before["inodes"][0], "total de inodes diverge de df")
        require(close_to(root["inodes"]["free"], [ref["inodes"][1] for ref in (before, after)], 64),
                "inodes livres divergem de df")
    else:
        require(root["inodes"] is None, "resultado inesperado para inodes indisponíveis")
    require(close_to(sample["uptime_seconds"], [before["uptime"], after["uptime"]], 0.1), "uptime diverge de /proc/uptime")
    require(len(sample["load_average"]) == 3 and all(value >= 0 for value in sample["load_average"]), "carga média inválida")
    ticks = sample["cpu_baseline"]["ticks"]
    require(all(close_to(value, (left, right), 2) for value, left, right in zip(ticks, before["cpu"], after["cpu"])),
            "contadores de CPU divergem de /proc/stat")


def main():
    require(os.geteuid() == 0, "execute a verificação com sudo. A coleta roda sob a conta do painel")
    collector_uid = pwd.getpwnam(ACCOUNT).pw_uid
    require(collector_uid != 0, "a conta do painel deve ter um UID sem privilégios root")
    before_state = protected_state()
    command = ("/usr/sbin/runuser", "-u", ACCOUNT, "--", "/usr/bin/python3", "-I", "-B", str(COLLECTOR))
    require(int(run("/usr/sbin/runuser", "-u", ACCOUNT, "--", "id", "-u")) == collector_uid,
            "identidade inesperada para coleta")
    before = reference()
    first = json.loads(run(*command))
    verify_sample(first, before, reference())
    require(first["cpu_percent"] is None, "primeira amostra inventou uma porcentagem de CPU")
    time.sleep(1)
    before = reference()
    second = json.loads(run(*command, "--previous-stdin", input=json.dumps(first)))
    verify_sample(second, before, reference())
    adjustment = [right - left for left, right in zip(first["cpu_baseline"]["ticks"], second["cpu_baseline"]["ticks"])]
    expected = 100 - 100 * (adjustment[3] + adjustment[4]) / sum(adjustment)
    require(abs(second["cpu_percent"] - expected) <= 0.01, "CPU calculada diverge dos deltas de /proc/stat")
    require(protected_state() == before_state, "estado de serviço ou arquivo de configuração mudou durante o ensaio")
    print(f"OK duas amostras sob {ACCOUNT} (UID {collector_uid}), primeira CPU indisponível e CPU por intervalo conferida.")
    print("OK RAM, swap, disco, inodes, carga média e uptime confrontados com as fontes do Debian.")
    print(f"CPU no intervalo {second['cpu_percent']}%; RAM total {second['memory']['total_bytes'] / MIB:.1f} MiB; "
          f"RAM usada {second['memory']['used_bytes'] / MIB:.1f} MiB.")
    print("RESULTADO: coleta validada. Configurações e estado dos serviços preservados.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, ZeroDivisionError, subprocess.SubprocessError) as error:
        raise SystemExit(f"FALHA: {error}") from None
