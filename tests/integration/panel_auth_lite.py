"""Measure authentication in the disposable Debian HTTPS smoke environment."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean, median
from threading import Barrier, BrokenBarrierError
import math
import hashlib
import secrets
import os
import re
import sqlite3
import time

from panel_base_smoke import csrf_token, fixture_code, get_cookie, https_request, require


def children(pid):
    return [int(child) for child in Path(f"/proc/{pid}/task/{pid}/children").read_text().split()]


def process_memory(pids):
    pss = rss = 0
    have_pss = True
    for pid in pids:
        try:
            with Path(f"/proc/{pid}/status").open() as status:
                for line in status:
                    if line.startswith("VmRSS:"):
                        rss += int(line.split()[1])
                        break
            with Path(f"/proc/{pid}/smaps_rollup").open() as status:
                for line in status:
                    if line.startswith("Pss:"):
                        pss += int(line.split()[1])
                        break
        except PermissionError:
            have_pss = False
        except (FileNotFoundError, ProcessLookupError):
            # An ondemand worker can exit between reading its PID and its memory usage.
            continue
    return pss / 1024 if have_pss else None, rss / 1024


def vm_sample():
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value, *_ = line.split()
        memory[key] = int(value)
    with Path("/proc/stat").open() as stat:
        ticks = [int(value) for value in stat.readline().split()[1:9]]
    return (sum(ticks), ticks[3] + ticks[4],
            (memory["MemTotal:"] - memory["MemAvailable:"]) / 1024,
            (memory["SwapTotal:"] - memory["SwapFree:"]) / 1024)


def vm_counters():
    counters = dict(line.split() for line in Path("/proc/vmstat").read_text().splitlines())
    return {name: int(counters[name]) for name in ("pswpin", "pswpout", "oom_kill")}


def cpu_percent(previous, current):
    total = current[0] - previous[0]
    idle = current[1] - previous[1]
    return 100 * (total - idle) / total if total > 0 else 0


def collect_window(title, duration, nginx, fpm, load=None):
    before = vm_counters()
    vm, memory = [], []
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(load, start) if load else None
        for tick in range(duration * 10 + 1):
            time.sleep(max(0, start + tick / 10 - time.monotonic()))
            workers = children(fpm)
            memory.append((process_memory([nginx]), process_memory([fpm, *workers]), len(workers)))
            if tick % 10 == 0:
                vm.append(vm_sample())
        if pending:
            require(pending.done(), "carga ultrapassou a janela de medição")
            results = pending.result()
        else:
            results = []
    after = vm_counters()
    print(f"=== {title} | {duration} s | VM a cada 1 s, processos a cada 0,1 s ===", flush=True)
    sampled_cpu = [cpu_percent(left, right) for left, right in zip(vm, vm[1:])]
    print(f"CPU da VM: média={cpu_percent(vm[0], vm[-1]):.1f}%; pico amostrado={max(sampled_cpu):.1f}%")
    for label, values in (("RAM estimada da VM", [row[2] for row in vm]), ("Swap usada", [row[3] for row in vm])):
        print(f"{label}: média={mean(values):.1f} MiB; pico amostrado={max(values):.1f} MiB")
    for index, label in enumerate(("Nginx temporário", "PHP-FPM temporário (master + workers)")):
        modes = [row[index] for row in memory]
        use_pss = all(pss is not None for pss, _ in modes)
        values = [pss if use_pss else rss for pss, rss in modes]
        measure = "PSS" if use_pss else "RSS somado"
        print(f"{label}, {measure}: média={mean(values):.1f} MiB; pico amostrado={max(values):.1f} MiB")
    print(f"Pico de workers PHP-FPM residentes no pool: {max(row[2] for row in memory)}")
    print("Contadores da VM (delta): " + ", ".join(f"{name}={after[name] - before[name]}" for name in before), flush=True)
    return results


def password_flow(port, tls, user, password, source, barrier=None):
    status, page, headers = https_request(port, tls, "/login", source=source)
    require(status == 200, f"formulário de login respondeu HTTP {status}")
    fields = {"username": user, "password": password, "csrf": csrf_token(page)}
    token = get_cookie(headers).value
    if barrier:
        try:
            barrier.wait(timeout=5)
        except BrokenBarrierError as error:
            raise RuntimeError("os dois clientes não alcançaram o envio simultâneo da senha") from error
    started = time.monotonic()
    result = https_request(port, tls, "/login", "POST", token, fields, source)
    return result, (time.monotonic() - started) * 1000


def submit_totp(port, tls, headers, code, source):
    token = get_cookie(headers).value
    status, page, _ = https_request(port, tls, "/mfa", token=token, source=source)
    require(status == 200, f"formulário de MFA respondeu HTTP {status}")
    fields = {"csrf": csrf_token(page), "factor": "totp", "code": code(page)}
    return https_request(port, tls, "/mfa", "POST", token, fields, source)


def enroll_accounts(port, tls, source_user, password, database, count):
    accounts = [f"lite-fixture-{index + 1}" for index in range(count)]
    with sqlite3.connect(database) as connection:
        stored_hash, created_at = connection.execute(
            "SELECT password_hash, created_at FROM administrators WHERE username = ?", (source_user,),
        ).fetchone()
        parameters = re.match(r"\$argon2id\$v=\d+\$m=(\d+),t=(\d+),p=(\d+)\$", stored_hash)
        require(parameters is not None, "configuração Argon2id inesperada na conta de teste")
        connection.executemany("INSERT INTO administrators (username,password_hash,created_at) VALUES (?,?,?)",
                               [(user, stored_hash, created_at) for user in accounts])
    memory, iterations, threads = parameters.groups()
    print(f"Argon2id dos dados de teste: memória={memory} KiB; iterações={iterations}; threads={threads}", flush=True)
    enrolled = []
    for user in accounts:
        (status, _, headers), _ = password_flow(port, tls, user, password, "127.0.0.2")
        require(status == 200 and headers.get("content-location") == "/mfa", f"senha de preparação respondeu HTTP {status}")

        def enrollment_code(page):
            match = re.search(r'id="totp-secret">([A-Z2-7]{32})</code>', page)
            require(match is not None, "chave de teste indisponível no cadastro")
            seed = match.group(1)
            elapsed = time.time() % 30
            if elapsed > 29:
                time.sleep(30 - elapsed + 0.1)
            step = int(time.time()) // 30 - 1
            enrolled.append((user, seed))
            return fixture_code(seed, step)

        status, _, _ = submit_totp(port, tls, headers, enrollment_code, "127.0.0.2")
        require(status == 200, f"cadastro TOTP de teste respondeu HTTP {status}")
    return enrolled


def owner_sessions(database, username, count):
    """Fixture only: independent, authenticated owner sessions in a disposable DB."""
    require(database.parents[1].parent == Path("/run") and
            database.parents[1].name.startswith("vps-panel-base-"), "banco de teste obrigatório")
    tokens = [secrets.token_hex(32) for _ in range(count)]
    with sqlite3.connect(database) as db:
        rows = db.execute("SELECT id FROM administrators WHERE username=?", (username,)).fetchall()
        require(len(rows)==1 and db.execute("SELECT COUNT(*) FROM administrators").fetchone()==(1,),
                "administrador único obrigatório")
        now=int(time.time())
        db.executemany("INSERT INTO administrator_sessions(token_hash,administrator_id,csrf_token,expires_at,absolute_at) VALUES(?,?,?,?,?)",
                       [(hashlib.sha256(token.encode()).hexdigest(),rows[0][0],secrets.token_hex(32),now+1200,now+28800) for token in tokens])
    return tokens


def paired_load(port, tls, password, accounts, start, spacing):
    def authenticate(account, valid, barrier):
        user, seed = account
        began = time.monotonic()
        source = "127.0.0.1"
        candidate = password if valid else 'senha-de-teste-invalida'
        (status, _, headers), password_ms = password_flow(port, tls, user, candidate, source, barrier)
        if not valid:
            require(status == 401, f"senha inválida respondeu HTTP {status}, esperava 401")
            return False, password_ms, (time.monotonic() - began) * 1000

        require(status == 200 and headers.get("content-location") == "/mfa", f"senha válida respondeu HTTP {status}")
        status, _, headers = submit_totp(port, tls, headers, lambda _: fixture_code(seed, int(time.time()) // 30), source)
        require(status == 303 and headers.get("location") == "/admin", f"TOTP de teste respondeu HTTP {status}")
        token = get_cookie(headers).value
        status, page, _ = https_request(port, tls, "/admin", token=token, source=source)
        require(status == 403 and "super_admin_required" in page, f"identidade adicional não foi bloqueada: HTTP {status}")
        elapsed = (time.monotonic() - began) * 1000
        # Denied identities have no privileged page and hence no exposed CSRF token.
        # The entire synthetic database is removed by the enclosing smoke fixture.
        return True, password_ms, elapsed

    results = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for index, account in enumerate(accounts):
            due = start + 0.2 + index * spacing
            time.sleep(max(0, due - time.monotonic()))
            barrier = Barrier(2)
            valid = pool.submit(authenticate, account, True, barrier)
            rejected = pool.submit(authenticate, account, False, barrier)
            results.extend((valid.result(), rejected.result()))
    return results


def report_latency(label, samples):
    ordered = sorted(samples)
    p95 = ordered[math.ceil(0.95 * len(ordered)) - 1]
    print(f"{label}: n={len(samples)}; mediana={median(samples):.1f} ms; p95={p95:.1f} ms; máximo={ordered[-1]:.1f} ms")


def measure_authentication(port, tls, username, password, database, nginx, fpm):
    duration, spacing, count = 30, 4, 7
    accounts = enroll_accounts(port, tls, username, password, database, count)
    detected = {line.split()[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
    print(f"VM: {len(os.sched_getaffinity(0))} CPUs disponíveis; RAM total={detected['MemTotal:'] / 1024:.1f} MiB; "
          f"swap total={detected['SwapTotal:'] / 1024:.1f} MiB", flush=True)
    deadline = time.monotonic() + 15
    while children(fpm):
        require(time.monotonic() < deadline, "workers temporários não entraram em repouso")
        time.sleep(0.1)
    collect_window("REPOUSO", duration, nginx, fpm)
    print(f"Carga: {count} pares, um a cada {spacing} s; 2 clientes; 1 login completo e 1 senha inválida por par.", flush=True)
    rows = collect_window("CARGA DE AUTENTICAÇÃO", duration, nginx, fpm,
                          lambda start: paired_load(port, tls, password, accounts, start, spacing))
    valid = [row[2] for row in rows if row[0]]
    rejected = [row[2] for row in rows if not row[0]]
    require(len(valid) == len(rejected) == count, "quantidade de autenticações divergente")
    print(f"Resultados: {len(valid)} autenticações TOTP de identidades adicionais bloqueadas com HTTP 403; {len(rejected)} senhas rejeitadas com HTTP 401.")
    report_latency("POST da senha (todos os envios válidos e inválidos)", [row[1] for row in rows])
    report_latency("Autenticação e recusa de acesso administrativo", valid)
    report_latency("Tentativa com senha inválida", rejected)
