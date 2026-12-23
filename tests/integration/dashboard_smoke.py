"""Synthetic seven-day history in the disposable HTTPS test stack."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from contextlib import closing

ROOT = Path(__file__).resolve().parents[2]


def check_dashboard(request, active, database, require):
    path = database.parents[1] / "metrics/metrics.sqlite3"
    owner = path.parent.stat()
    require(not path.exists(), "histórico de teste inesperado")
    require("Métricas indisponíveis" in request("/admin", token=active)[1], "ausência não sinalizada")
    require(not path.exists(), "a consulta criou um banco")
    require(request("/admin?range[]=7d", token=active)[0] == 400, "janela inválida aceita")
    require(request("/admin?refresh=1")[0] == 303, "consulta pública")
    health = path.with_name("health.sqlite3")
    def check_card(expected):
        status, page, _ = request("/admin?refresh=1", token=active)
        require(status == 200 and expected in page and "HTTPS local" in page, "estado ausente: "+expected)

    check_card("Recuperado em")
    check_card("Crítico")
    with closing(sqlite3.connect(health)) as local:
        for outcome, label in (("offline", "Indisponível"), ("expired", "Certificado vencido"),
                               ("tls", "Falha na validação TLS")):
            local.execute("UPDATE checks SET outcome=?, expires=NULL WHERE target='https'", (outcome,))
            local.commit()
            check_card(label)
        local.execute("UPDATE checks SET checked=checked-600,minute=minute-10")
        local.commit()
        check_card("Verificação atrasada")
    print("OK alertas HTTPS, vencimento, indisponibilidade, retomada e atraso no painel autenticado.")
    token_hash = hashlib.sha256(active.encode()).hexdigest()
    end = int(time.time()) // 60

    def sample(minute, disk):
        stamp = minute * 60
        volume = {"used_bytes": disk, "total_bytes": 100}
        return minute, stamp, json.dumps({
            "sampled_at": stamp, "version": 1, "cpu_baseline": {"boot_id": "private-marker"},
            "cpu_percent": 12, "memory": volume, "swap": None, "root_filesystem": volume,
            "load_average": [0.2, 0.1, 0.3], "uptime_seconds": 500,
        })

    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        db.execute((ROOT / "database/metrics_v1.sql").read_text())
        db.execute("PRAGMA application_id=0x5650534D")
        db.execute("PRAGMA user_version=1")
        db.executemany("INSERT INTO samples VALUES (?,?,?)",
                       (sample(m, 95 if m >= end-10 else 40) for m in range(end-10079, end-4)))
        db.commit()
        os.chown(path, owner.st_uid, owner.st_gid)
        status, page, headers = request("/admin?range=7d", token=active)
        require(status == 200 and "Coleta atrasada" in page and page.count("Disco em alerta desde") == 1,
                "atraso ou deduplicação incorreta")
        require("nonce-" in headers["content-security-policy"] and 'id="metrics"' in page, "CSP ou painel ausente")
        db.execute("INSERT INTO samples VALUES (?,?,?)", sample(end-1, 87))
        db.commit()
        require("Disco em alerta desde" in request("/admin", token=active)[1], "histerese incorreta")
        db.execute("INSERT INTO samples VALUES (?,?,?)", sample(end, 80))
        db.commit()
    with closing(sqlite3.connect(database)) as auth:
        def expire(stamp):
            auth.execute("UPDATE administrator_sessions SET expires_at=? WHERE token_hash=?", (stamp, token_hash))
            auth.commit()

        expires = int(time.time()) + 90
        expire(expires)
        for window, maximum in (("1h", 60), ("24h", 144), ("7d", 168)):
            status, body, headers = request("/admin?refresh=1&range=" + window, token=active)
            require(status == 200 and headers.get("x-dashboard") == "metrics" and body.count("<svg") == 4,
                    "gráficos ausentes")
            count = body.count("<circle")
            require(3*(maximum-6) <= count <= 3*maximum, "quantidade de pontos divergente")
            require("Disco normalizado" in body and "Coleta retomada" in body
                    and "Coleta atrasada" not in body and "private-marker" not in body
                    and "csrf" not in body and "12,0%" in body, "recuperação ou isolamento incorreto")
        require(auth.execute("SELECT expires_at FROM administrator_sessions WHERE token_hash=?",
                             (token_hash,)).fetchone() == (expires,), "consulta renovou sessão")
        expire(1)
        require(request("/admin?refresh=1", token=active)[0] == 303, "sessão expirada aceita")
        expire(expires)
    print("OK dashboard HTTPS, quatro gráficos, janelas de 1 h, 24 h e 7 dias, lacunas e limites de pontos.")
    print("OK alertas de disco e atraso, deduplicação, recuperação e expiração sem renovação automática.")
