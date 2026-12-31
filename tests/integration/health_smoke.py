"""Exercise the monitor under the unprivileged panel account in a temporary stack."""
from contextlib import closing
from pathlib import Path
import os
import resource
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "agent/src"))
import local_health as health


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def main(work, http, https, full):
    require(os.geteuid() != 0 and work.parent == Path("/run") and work.name.startswith("vps-panel-base-"),
            "ambiente de teste inválido")
    path = work/"metrics/health.sqlite3"
    require(not os.path.lexists(path), "banco já existente")
    health.TARGETS = {"http": http, "https": https}
    health.CA = work/"cert.pem"
    for invalid in ("http://example.invalid", "file", "127.0.0.1", "HTTPS", "http:80"):
        try:
            health.probe(invalid)
        except ValueError:
            continue
        raise RuntimeError("destino aceito")
    now = int(time.time())
    wall = time.monotonic()
    cpu = time.process_time()
    checks = {target: health.probe(target) for target in health.TARGETS}
    require(all(value[0] == "ok" for value in checks.values()), "sonda local falhou")
    require(now < checks["https"][1] <= now+86500, "validade do certificado de teste")
    health.save(path, now-10080*60, checks)
    print(f"OK HTTP e HTTPS locais, certificado curto e destinos bloqueados. "
          f"Primeiro ciclo {1000*(time.monotonic()-wall):.1f} ms, CPU {1000*(time.process_time()-cpu):.1f} ms, "
          f"RSS máximo {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB.", flush=True)
    if full:
        with closing(sqlite3.connect(path)) as db:
            db.executemany("INSERT INTO checks VALUES (?,?,?,?,?,?)",
                           ((name, m, m*60, *value) for name, value in checks.items()
                            for m in range(now//60-10079, now//60-2)))
            db.commit()
    for offset in (120, 60):
        health.save(path, now-offset, {"http": ("offline", None, 1), "https": checks["https"]})
    health.save(path, now, checks)
    health.save(path, now, checks)
    with closing(sqlite3.connect(path)) as db:
        count, oldest = db.execute("SELECT count(*),min(minute) FROM checks").fetchone()
        require(count == (20160 if full else 6) and oldest > now//60-10080, "retenção ou duplicação")
    print(f"OK retenção, falha e recuperação sintéticas. Histórico local: {count} linhas, {path.stat().st_size} bytes.",
          flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] == "full")
