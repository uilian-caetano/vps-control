"""Read one host metrics sample without changing system state."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import time
import uuid


PROC = Path("/proc")
AGENT_SOCKET = Path("/run/vps-control/agent.sock")
FRAME_LIMIT = 8192


def read_source(path):
    try:
        return path.read_text(encoding="ascii")
    except (OSError, UnicodeError):
        return ""


def cpu_counters(stat, boot_id):
    system = next((line.split() for line in stat.splitlines() if line.startswith("cpu ")), [])
    raw = system[1:9]
    if len(raw) != 8 or not all(re.fullmatch(r"[0-9]{1,20}", value) for value in raw):
        return None
    try:
        identifier = str(uuid.UUID(boot_id.strip()))
    except ValueError:
        return None
    # The later guest columns are already included in user and nice.
    return {"boot_id": identifier, "ticks": [int(value) for value in raw]}


def cpu_percent(current, previous):
    if current is None or not isinstance(previous, dict) or current["boot_id"] != previous.get("boot_id"):
        return None
    ticks = previous.get("ticks")
    if not isinstance(ticks, list) or len(ticks) != 8:
        return None
    if any(type(value) is not int or value < 0 or value > now for value, now in zip(ticks, current["ticks"])):
        return None
    delta = [now - before for now, before in zip(current["ticks"], ticks)]
    total = sum(delta)
    if total == 0:
        return None
    return round(100 * (total - delta[3] - delta[4]) / total, 2)


def nonnegative_numbers(text, count):
    fields = text.split()[:count]
    if len(fields) != count:
        return None
    try:
        numbers = [float(field) for field in fields]
    except ValueError:
        return None
    return numbers if all(math.isfinite(value) and value >= 0 for value in numbers) else None


def capacity(total, available):
    if total is None or available is None or not 0 <= available <= total:
        return None
    return {"total_bytes": total, "available_bytes": available, "used_bytes": total - available}


def memory_usage(text):
    memory = {}
    for field, amount in re.findall(r"^(MemTotal|MemAvailable|SwapTotal|SwapFree):[ \t]+([0-9]{1,20})[ \t]+kB[ \t]*$", text, re.M):
        memory[field] = int(amount) * 1024
    return (
        capacity(memory.get("MemTotal"), memory.get("MemAvailable")),
        capacity(memory.get("SwapTotal"), memory.get("SwapFree")),
    )


def filesystem_usage(root):
    try:
        space = os.statvfs(root)
    except OSError:
        return None
    unit = space.f_frsize or space.f_bsize
    if unit <= 0 or not 0 <= space.f_bavail <= space.f_bfree <= space.f_blocks:
        return None
    inodes = None
    if space.f_files > 0 and 0 <= space.f_ffree <= space.f_files:
        inodes = {"total": space.f_files, "free": space.f_ffree}
    return {
        "total_bytes": space.f_blocks * unit,
        "available_bytes": space.f_bavail * unit,
        "used_bytes": (space.f_blocks - space.f_bfree) * unit,
        "inodes": inodes,
    }


def collect(previous=None, *, proc=PROC, root=Path("/")):
    current = cpu_counters(read_source(proc / "stat"), read_source(proc / "sys/kernel/random/boot_id"))
    ram, swap = memory_usage(read_source(proc / "meminfo"))
    uptime = nonnegative_numbers(read_source(proc / "uptime"), 1)
    return {
        "version": 1,
        "sampled_at": int(time.time()),
        "cpu_percent": cpu_percent(current, previous),
        "cpu_baseline": current,
        "load_average": nonnegative_numbers(read_source(proc / "loadavg"), 3),
        "memory": ram,
        "swap": swap,
        "uptime_seconds": uptime[0] if uptime else None,
        "root_filesystem": filesystem_usage(root),
    }


def agent_health(path=AGENT_SOCKET):
    request_id = str(uuid.uuid4())
    request = {"version": 1, "request_id": request_id, "operation": "ping", "params": {}}
    expected = {"version": 1, "request_id": request_id, "ok": True, "result": {"status": "ok"}}
    deadline = time.monotonic() + 2
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(2)
            connection.connect(str(path))
            connection.settimeout(max(0, deadline - time.monotonic()))
            connection.sendall(json.dumps(request).encode("utf-8") + b"\n")
            data = bytearray()
            while len(data) < FRAME_LIMIT:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                connection.settimeout(remaining)
                block = connection.recv(FRAME_LIMIT - len(data))
                if not block:
                    break
                data.extend(block)
                if b"\n" in data:
                    frame, _, extra = data.partition(b"\n")
                    reply = json.loads(frame)
                    if (not extra and reply == expected and type(reply["version"]) is int and reply["ok"] is True):
                        return "ok"
                    break
    except (OSError, ValueError, RecursionError):
        pass
    return "unavailable"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-stdin", action="store_true", help="recebe a amostra anterior em JSON pela entrada padrão")
    parser.add_argument("--check-agent", action="store_true", help="consulta o ping do agente local sob demanda")
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or os.geteuid() == 0:
        parser.error("execute o coletor no Linux com uma conta sem privilégios root")
    previous = None
    if args.previous_stdin:
        raw = sys.stdin.buffer.read(FRAME_LIMIT + 1)
        try:
            if len(raw) > FRAME_LIMIT:
                raise ValueError
            last = json.loads(raw)
            if not isinstance(last, dict) or type(last.get("version")) is not int or last["version"] != 1:
                raise ValueError
            previous = last.get("cpu_baseline")
        except (ValueError, RecursionError):
            parser.error("amostra anterior inválida")
    sample = collect(previous)
    if args.check_agent:
        sample["agent_status"] = agent_health()
    print(json.dumps(sample, allow_nan=False))


if __name__ == "__main__":
    main()
