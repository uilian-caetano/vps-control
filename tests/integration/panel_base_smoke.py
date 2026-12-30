"""Run an isolated Nginx/FPM and first-administrator smoke test on Debian 13."""

import argparse
import base64
import contextlib
from concurrent.futures import ThreadPoolExecutor
from http.cookies import SimpleCookie
from urllib.parse import urlencode
import errno
import grp
import http.client
import hashlib
import hmac
import json
import os
import pty
import pwd
import re
import select
import shutil
import signal
import secrets
import ssl
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = "vps-control-panel"
NGINX = "/usr/sbin/nginx"
FPM = "/usr/sbin/php-fpm8.4"
PHP = "/usr/bin/php8.4"
RUNUSER = "/usr/sbin/runuser"

FILES = (
    "src/app/DisplayTime.php",
    "src/app/LocalHealth.php",
    "src/resources/health.php",
    "src/resources/qrcode.js",
    "src/app/Capacity.php", "src/app/Dashboard.php",
    "src/resources/admin.php",
    "src/resources/auth_style.php",
    "src/resources/cdns-logo.webp",
    "src/app/AdminBoundary.php",
    "src/app/ComponentJobs.php",
    "src/app/SiteDataJobs.php",
    "BUILD", "VERSION",
    "src/resources/dashboard.php",
    "src/app/AdministratorBootstrap.php",
    "src/app/PanelDatabase.php",
    "src/app/Authentication.php",
    "src/app/AttemptLimiter.php",
    "src/app/Mfa.php",
    "src/app/SecurityAudit.php",
    "src/routes/auth.php",
    "src/bin/migrate-sessions.php",
    "src/bin/auth-security.php",
    "src/bin/prepare-mfa.php",
    "src/bin/recover-admin.php",
    "src/bin/interactive-password.php",
    "database/migrations/002_admin_sessions.sql",
    "database/migrations/003_administrator_mfa.sql",
    "database/migrations/004_auth_security.sql",
    "src/bin/create-first-admin.php",
    "src/public/index.php",
    "database/migrations/001_initial_administrator.sql",
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def service_state():
    units = ("nginx", "php8.4-fpm", "vps-control-agent.socket", "vps-control-panel-web.service",
             "vps-control-panel-fpm.service", "vps-control-audit-prune.timer")
    if Path("/proc/1/comm").read_text().strip() != "systemd":
        return ()
    values = []
    for unit in units:
        result = subprocess.check_output(
            ["systemctl", "show", "-p", "ActiveState,MainPID", unit],
            text=True, timeout=5,
        )
        values.append(result)
    return tuple(values)


def configuration_state():
    result = {}
    for tree in (Path("/etc/nginx"), Path("/etc/php/8.4/fpm"), Path("/etc/vps-control")):
        for path in tree.rglob("*"):
            if path.is_symlink():
                result[path] = os.readlink(path)
            elif path.is_file():
                result[path] = path.read_bytes()
    return result


def local_http(port, path, method="GET", tls=None):
    if tls:
        request = http.client.HTTPSConnection("127.0.0.1", port, context=tls, timeout=5)
    else:
        request = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        request.request(method, path)
        response = request.getresponse()
        return response.status, response.read(1024), response.getheader("Cache-Control")
    finally:
        request.close()


def wait_until(process, test):
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        require(process.poll() is None, "o processo temporário encerrou")
        if test():
            return
        time.sleep(0.1)
    raise RuntimeError("tempo de espera pelo serviço temporário esgotado")


@contextmanager
def running(args, log, **credentials):
    with log.open("w+") as output:
        process = subprocess.Popen(args, stdout=output, stderr=output, **credentials)
        try:
            yield process
        except Exception:
            output.seek(0)
            print(output.read(3000), flush=True)
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def tcp_ready(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def scripted_password(command, password, *, recovery=False):
    """Use a PTY and a synthetic password for isolated validation."""
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(command[0], command)

    expected = [b"Nova senha do administrador:" if recovery else b"Senha do primeiro administrador:", b"Confirme a senha:"]
    success = b"OK senha redefinida" if recovery else b"OK primeiro administrador criado."
    transcript = bytearray()
    deadline = time.monotonic() + 25
    exited = False
    try:
        while time.monotonic() < deadline:
            readable, _, _ = select.select([fd], [], [], 0.5)
            if not readable:
                continue
            try:
                chunk = os.read(fd, 4096)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                break
            if not chunk:
                break
            transcript.extend(chunk)
            if expected and expected[0] in transcript:
                expected.pop(0)
                time.sleep(0.1)
                os.write(fd, password + b"\n")
        else:
            raise RuntimeError("timeout aguardando comando interativo")
        _, status = os.waitpid(pid, 0)
        exited = True
        require(not expected and os.waitstatus_to_exitcode(status) == 0
                and success in transcript,
                "o comando interativo não terminou com sucesso: "
                + transcript.replace(password, b"[redacted]").decode("utf-8", errors="replace")[-600:])
        require(password not in transcript, "a senha de teste apareceu na saída do terminal")
    finally:
        os.close(fd)
        if not exited:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)


def verify_admin(command, database, username):
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        row = connection.execute(
            "SELECT username, substr(password_hash, 1, 10) FROM administrators"
        ).fetchall()
        require(row == [(username.lower(), "$argon2id$")], "administrador ou hash inesperado")
        require(connection.execute("SELECT COUNT(*) FROM administrator_bootstrap").fetchone() == (1,),
                "registro de conclusão ausente")
        require(connection.execute("PRAGMA integrity_check").fetchone() == ("ok",),
                "SQLite temporário falhou na verificação de integridade")
    with open("/dev/null", "rb") as null:
        blocked = subprocess.run(
            command, stdin=null, text=True, capture_output=True, timeout=10, check=False,
        )
    require(blocked.returncode != 0 and "bootstrap do administrador já foi concluído" in blocked.stdout + blocked.stderr,
            "nova tentativa de criação não foi bloqueada pelo estado do bootstrap")


def https_request(port, tls, path, method="GET", token=None, fields=None, source="127.0.0.1", extra_headers=None):
    headers = dict(extra_headers or {})
    if token is not None:
        headers["Cookie"] = f"__Host-vps_control_session={token}"
    body = None
    if fields is not None:
        body = urlencode(fields)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    with contextlib.closing(http.client.HTTPSConnection(
        "127.0.0.1", port, context=tls, timeout=5, source_address=(source, 0),
    )) as client:
        client.request(method, path, body, headers)
        response = client.getresponse()
        return response.status, response.read(262144).decode("utf-8"), {
            name.lower(): value for name, value in response.getheaders()
        }


def csrf_token(body):
    found = re.search(r'name="csrf" value="([a-f0-9]{64})"', body)
    require(found is not None, "token CSRF ausente")
    return found.group(1)


def get_cookie(headers):
    cookie = SimpleCookie(headers.get("set-cookie", ""))["__Host-vps_control_session"]
    require(
        cookie["secure"] and cookie["httponly"] and cookie["samesite"].lower() == "strict"
        and cookie["path"] == "/" and not cookie["domain"],
        "atributos do cookie de sessão divergentes",
    )
    return cookie


def fixture_code(seed, step):
    digest = hmac.digest(base64.b32decode(seed), step.to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 15
    return f"{(int.from_bytes(digest[offset:offset + 4], 'big') & 0x7fffffff) % 1000000:06d}"


def auth_flow(port, tls, username, password, app, database, mfa_key):
    def request(path, method="GET", token=None, fields=None):
        return https_request(port, tls, path, method, token, fields)

    def login(secret_password=password, test_rejection=False):
        status, body, headers = request("/login")
        require(status == 200 and 'alt="CDNS"' in body and 'data:image/webp;base64,' in body
                and "img-src data:" in headers.get("content-security-policy",""),
                "formulário HTTPS, logo ou CSP indisponível")
        anonymous = get_cookie(headers).value
        fields = {"username": username, "password": secret_password, "csrf": csrf_token(body)}
        if test_rejection:
            wrong_csrf = fields | {"csrf": "invalid"}
            require(request("/login", "POST", anonymous, wrong_csrf)[0] == 403, "login aceitou CSRF inválido")
            wrong_password = fields | {"password": "invalid fixture"}
            require(request("/login", "POST", anonymous, wrong_password)[0] == 401, "login aceitou senha inválida")
        status, initial_mfa, headers = request("/login", "POST", anonymous, fields)
        require(status == 200 and headers.get("content-location") == "/mfa"
                and 'autocomplete="one-time-code"' in initial_mfa and 'action="/mfa"' in initial_mfa
                and 'data:image/webp;base64,' in initial_mfa and "img-src data:" in headers.get("content-security-policy",""),
                "senha válida não exibiu desafio de MFA diretamente")
        pending = get_cookie(headers).value
        require(pending != anonymous, "ID da pré-sessão foi reutilizado")
        require(request("/admin", token=anonymous)[2].get("location") == "/login", "pré-sessão manteve acesso")
        require(request("/admin", token=pending)[2].get("location") == "/mfa", "senha isolada liberou a administração")
        require(request("/admin?refresh=1", token=pending)[2].get("location") == "/mfa", "consulta antes do MFA")
        status, page, _ = request("/mfa", token=pending)
        require(status == 200 and csrf_token(page)==csrf_token(initial_mfa), "formulário de MFA indisponível em HTTPS")
        # Reproduce a browser sending the old password form a second time
        # with the freshly rotated pending challenge cookie. It must render
        # the existing MFA form, without accepting a credential or creating
        # a new session, and the old anonymous cookie must remain invalid.
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
            counts_before=tuple(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                                for table in ("administrator_sessions","administrator_mfa_challenges","security_audit_events"))
        repeated, repeated_page, repeat_headers = request("/login", "POST", pending, fields)
        require(repeated == 200 and csrf_token(repeated_page) == csrf_token(page)
                and 'autocomplete="one-time-code"' in repeated_page
                and "set-cookie" not in repeat_headers, "reenvio da senha não mostrou o mesmo desafio")
        if test_rejection:
            # Exact old-form POST with the original *revoked* anonymous cookie
            # recovers the same live pending cookie only after password recheck.
            stale, stale_page, stale_headers = request("/login", "POST", anonymous, fields)
            require(stale == 200 and 'autocomplete="one-time-code"' in stale_page
                    and csrf_token(stale_page)==csrf_token(page)
                    and get_cookie(stale_headers).value==pending,
                    "reenvio concorrente com cookie antigo não recuperou o desafio exato")
            invalid,invalid_page,invalid_headers=request("/login","POST",anonymous,fields|{"csrf":"0"*64})
            require(invalid==403 and 'href="/login"' in invalid_page and "set-cookie" not in invalid_headers,
                    "reenvio com CSRF divergente não foi recusado")
            require(request("/mfa",token=anonymous)[2].get("location")=="/login",
                    "cookie anônimo revogado abriu MFA diretamente")
        require(request("/admin", token=pending)[2].get("location") == "/mfa", "reenvio liberou administração sem TOTP")
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
            counts_after=tuple(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                               for table in ("administrator_sessions","administrator_mfa_challenges","security_audit_events"))
        require(counts_before==counts_after, "reenvio do formulário alterou estado de autenticação")
        return pending, csrf_token(page), page

    def send(challenge, code, factor="totp", csrf=None):
        token, expected, _ = challenge
        return request("/mfa", "POST", token, {"code": code, "factor": factor, "csrf": csrf or expected})

    def active_cookie(challenge, headers):
        token = get_cookie(headers).value
        require(token != challenge[0], "ID do desafio foi reutilizado na sessão administrativa")
        require(request("/admin", token=challenge[0])[2].get("location") == "/login", "desafio consumido continuou válido")
        return token

    require(request("/admin")[0] == 303, "área administrativa ficou disponível sem autenticação")
    enrollment = login(test_rejection=True)
    match = re.search(r'id="totp-secret">([A-Z2-7]{32})</code>', enrollment[2])
    require(match is not None, "chave manual de TOTP indisponível no cadastro")
    require('id="totp-qr"' in enrollment[2] and 'otpauth://totp/VPS%20Control:' + username in enrollment[2]
            and '<script src=' not in enrollment[2], "QR local ausente")
    print("OK QR local no cadastro e alternativa manual.", flush=True)
    seed = match.group(1)
    step = int(time.time()) // 30
    initial = fixture_code(seed, step)
    require(send(enrollment, initial, csrf="invalid")[0] == 403, "cadastro aceitou CSRF inválido")
    require(send(enrollment, "invalid")[0] == 401, "cadastro aceitou código inválido")
    status, page, headers = send(enrollment, initial)
    require(status == 200 and seed not in page, "cadastro TOTP não foi confirmado")
    enrolled = active_cookie(enrollment, headers)
    codes = re.findall(r"<code>([0-9A-F]{8}(?:-[0-9A-F]{8}){3})</code>", page)
    require(len(set(codes)) == 8, "códigos de recuperação ausentes ou duplicados")
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        sealed, saved_step = connection.execute("SELECT encrypted_secret, last_step FROM administrator_totp").fetchone()
        hashes = {row[0] for row in connection.execute("SELECT code_hash FROM administrator_recovery_codes")}
    require(seed not in sealed and saved_step >= step and hashes == {
        hashlib.sha256(code.replace("-", "").lower().encode("ascii")).hexdigest() for code in codes
    }, "SQLite não protegeu a semente ou os códigos de recuperação")
    require(stat.S_IMODE(mfa_key.stat().st_mode) == 0o400 and mfa_key.stat().st_uid == database.stat().st_uid,
            "chave de MFA com modo ou proprietário divergente")
    print("OK cadastro TOTP confirmado, semente cifrada e códigos de recuperação armazenados como hashes.", flush=True)

    challenges = [login(), login()]
    require(all('id="totp-qr"' not in challenge[2] and seed not in challenge[2] and 'id="totp-secret"' not in challenge[2] for challenge in challenges),
            "o desafio de login exibiu a semente já cadastrada")
    require(send(challenges[0], initial)[0] == 401, "código usado no cadastro foi aceito novamente")
    next_step = max(saved_step + 1, int(time.time()) // 30)
    second = fixture_code(seed, next_step)
    if initial == second:
        time.sleep(max(0, (next_step * 30) - time.time() + 0.1))
        second = fixture_code(seed, next_step + 1)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda challenge: send(challenge, second), challenges))
    require(sorted(result[0] for result in results) == [303, 401], "reutilização simultânea de TOTP não foi bloqueada")
    winner = next(index for index, result in enumerate(results) if result[0] == 303)
    active = active_cookie(challenges[winner], results[winner][2])
    status, body, _ = request("/admin", token=active)
    require(status == 200 and username in body, "sessão válida não abriu a área administrativa")
    require('id="metrics"' in body and 'id="backups"' not in body and 'Entrega experimental</footer>' in body
            and body.rstrip().endswith("</script></body></html>"), "área administrativa truncada")
    # The branded layout intentionally separates these panels from the
    # overview. Verify each real authenticated HTTPS route remains complete.
    for section,element in (("components","componentes"),("backups","backups"),
                            ("security","seguranca"),("settings","timezone")):
        section_status,section_body,section_headers=request("/admin?section="+section,token=active)
        require(section_status==200 and f'id="{element}"' in section_body
                and f'href="/admin?section={section}" aria-current="page"' in section_body
                and 'id="metrics"' not in section_body and 'alt="CDNS"' in section_body
                and 'img-src data:' in section_headers.get("content-security-policy","")
                and section_body.rstrip().endswith("</script></body></html>"),
                "página administrativa incompleta: "+section)
    csrf = csrf_token(body)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from dashboard_smoke import check_dashboard
    check_dashboard(request, active, database, require)
    require(request("/logout", "POST", active, {"csrf": "invalid"})[0] == 403, "logout aceitou CSRF inválido")
    require(request("/logout", token=active)[0] == 405, "logout aceitou GET")
    require(request("/sessions/revoke-others", "POST", active, {"csrf": csrf})[0] == 303,
            "não foi possível encerrar outras sessões")
    require(request("/admin", token=enrolled)[0] == 303 and request("/admin", token=active)[0] == 200,
            "revogação não separou a sessão atual das demais")
    extra = login()
    status, _, headers = send(extra, codes[0], "recovery")
    require(status == 303 and headers.get("location") == "/admin", "código de recuperação não autenticou")
    recovered = active_cookie(extra, headers)
    require(send(login(), codes[0], "recovery")[0] == 401, "código de recuperação foi aceito duas vezes")
    require(request("/admin", token=active)[0] == 303, "recuperação não revogou a sessão anterior")
    print("OK HTTPS, CSRF, rotação do cookie, TOTP concorrente e recuperação de uso único.", flush=True)

    pending = login()
    new_password = secrets.token_urlsafe(24)
    command = [RUNUSER, "--pty", "-u", PANEL, "--", PHP, str(app / "src/bin/recover-admin.php"), str(database), username]
    scripted_password(command, new_password.encode("ascii"), recovery=True)
    require(request("/admin", token=recovered)[0] == 303 and request("/mfa", token=pending[0])[0] == 303,
            "recuperação local deixou sessão ou desafio anterior válido")
    status, page, headers = request("/login")
    require(status == 200 and request("/login", "POST", get_cookie(headers).value,
        {"username": username, "password": password, "csrf": csrf_token(page)})[0] == 401, "a senha anterior ainda autentica")
    renewed = login(new_password)
    new_seed = re.search(r'id="totp-secret">([A-Z2-7]{32})</code>', renewed[2])
    require(new_seed is not None and new_seed.group(1) != seed, "não foi exigido novo cadastro após recuperação local")
    require(send(renewed, codes[1], "recovery")[0] == 401, "código antigo aceito depois da recuperação local")
    status, _, headers = send(renewed, fixture_code(new_seed.group(1), int(time.time()) // 30))
    require(status == 200, "novo cadastro após recuperação local falhou")
    active = active_cookie(renewed, headers)
    status, page, _ = request("/admin", token=active)
    require(status == 200, "novo autenticador não liberou a administração")
    status, _, headers = request("/logout", "POST", active, {"csrf": csrf_token(page)})
    require(status == 303 and get_cookie(headers)["max-age"] == "0", "logout não removeu o cookie")
    require(request("/admin", token=active)[0] == 303, "sessão encerrada ainda aceitou acesso")
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        events = [event for event, in connection.execute("SELECT event FROM security_audit_events ORDER BY id")]
    lifecycle = [event for event in events if event in {"totp_enrolled", "recovery_code_used", "cli_recovery"}]
    require(lifecycle == ["totp_enrolled", "recovery_code_used", "cli_recovery", "totp_enrolled"] and {
        "password_accepted", "password_rejected", "mfa_accepted", "mfa_rejected", "recovery_rejected", "sessions_revoked", "logout",
    }.issubset(events), "eventos de autenticação e de MFA divergentes")
    print("OK recuperação pelo terminal, revogação, novo cadastro, auditoria e logout.", flush=True)


def security_flow(port, tls, app, database):
    def browser(origin):
        status, body, headers = https_request(port, tls, "/login", source=origin)
        require(status == 200, "formulário indisponível para cenário de limites")
        return get_cookie(headers).value, csrf_token(body)

    def denied(origin, client, name, sequence):
        token, csrf = client
        fields = {"csrf": csrf, "username": name, "password": "senha-sintetica-invalida"}
        headers = {"X-Forwarded-For": f"192.0.2.{sequence + 1}", "Forwarded": f"for=192.0.2.{sequence + 1}"}
        status, body, response = https_request(port, tls, "/login", "POST", token, fields, origin, headers)
        if status == 429:
            require(json.loads(body) == {"status": "too_many_attempts"} and 1 <= int(response["retry-after"]) <= 300,
                    "bloqueio sem resposta genérica ou Retry-After válido")
        return status

    origins = ("127.0.0.2", "127.0.0.3")
    clients = [browser(origin) for origin in origins]

    def same_account(index):
        slot = index % 2
        name = "LIMITE-CONTA" if slot else "limite-conta"
        return denied(origins[slot], clients[slot], name, index)

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(same_account, range(12)))
    require(responses.count(401) == 10 and responses.count(429) == 2,
            f"limite concorrente por conta divergente: {responses}")
    print(f"OK limite por conta concorrente: 10 admitidas e 2 bloqueadas em {time.monotonic() - started:.2f} s.", flush=True)

    origin = "127.0.0.4"
    client = browser(origin)
    for index in range(25):
        expected = 401 if index < 24 else 429
        require(denied(origin, client, f"limite-origem-{index}", index) == expected,
                "limite por IP divergente com nomes e cabeçalhos variados")
    require(denied("127.0.0.5", browser("127.0.0.5"), "limite-outra-origem", 0) == 401,
            "limite da origem foi aplicado a um IP diferente")
    print("OK limite por IP, isolamento entre origens e cabeçalhos de encaminhamento ignorados.", flush=True)

    now = int(time.time())
    with sqlite3.connect(database) as connection:
        stale = connection.execute(
            "INSERT INTO security_audit_events (event, occurred_at) VALUES ('logout', ?)", (now - 31 * 86400,),
        ).lastrowid
        fresh = connection.execute(
            "INSERT INTO security_audit_events (event, occurred_at) VALUES ('logout', ?)", (now - 29 * 86400,),
        ).lastrowid
    command = [RUNUSER, "-u", PANEL, "--", PHP, str(app / "src/bin/auth-security.php"), "prune", str(database)]
    subprocess.run(command, check=True, timeout=10)
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        ids = {row[0] for row in connection.execute("SELECT id FROM security_audit_events")}
        events = connection.execute("SELECT event, origin_key FROM security_audit_events").fetchall()
    require(stale not in ids and fresh in ids, "retenção não distinguiu evento expirado de recente")
    require(sum(event == "limit_reached" for event, _ in events) >= 2 and all(
        key is None or re.fullmatch(r"[0-9a-f]{64}", key) for _, key in events
    ), "auditoria de limites ou pseudonimização divergente")
    print("OK auditoria de limites, origem pseudonimizada e limpeza seletiva dos eventos expirados.", flush=True)


def verify_retention_units(work, app, database):
    units = []
    for suffix in ("service", "timer"):
        name = f"vps-control-audit-prune.{suffix}"
        unit = work / name
        content = (ROOT / "installer/templates" / name).read_text()
        unit.write_text(content.replace("@PANEL_APP@", str(app)).replace("@PANEL_DATABASE@", str(database))
                        .replace("@PANEL_DATABASE_DIRECTORY@", str(database.parent)))
        units.append(str(unit))
    subprocess.run(["/usr/bin/systemd-analyze", "verify", *units], check=True, timeout=15)
    print("OK unidades de retenção verificadas em diretório temporário.", flush=True)


def local_tls(work, web):
    cert, key = work / "cert.pem", work / "key.pem"
    subprocess.run(
        ["/usr/bin/openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
         "-keyout", str(key), "-out", str(cert)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
    )
    os.chown(key, web.pw_uid, web.pw_gid)
    key.chmod(0o600)
    cert.chmod(0o644)
    return cert, key, ssl.create_default_context(cafile=str(cert))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ci", action="store_true", help="usa uma senha sintética em PTY isolado")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--auth", action="store_true", help="testa login e sessões com HTTPS temporário")
    mode.add_argument("--measure-lite", action="store_true", help="mede autenticação concorrente em HTTPS temporário")
    mode.add_argument("--dashboard-lite", action="store_true", help="mede dashboard com sete dias sintéticos")
    args = parser.parse_args()
    needs_auth = args.auth or args.measure_lite or args.dashboard_lite
    require(os.geteuid() == 0, "execute o ensaio com sudo")
    os.umask(0o022)
    account = pwd.getpwnam(PANEL)
    web = pwd.getpwnam("www-data")
    require(account.pw_uid not in {0, web.pw_uid} and account.pw_gid == grp.getgrnam(PANEL).gr_gid,
            "identidade dedicada do painel indisponível")
    for executable in (NGINX, FPM, PHP, RUNUSER):
        require(Path(executable).is_file(), f"dependência ausente: {executable}")
    before = configuration_state()
    services = service_state()

    with tempfile.TemporaryDirectory(prefix="vps-panel-base-", dir="/run") as directory:
        work = Path(directory)
        work.chmod(0o755)
        app = work / "app"
        for filename in FILES:
            path = app / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / filename, path)
            path.chmod(0o644)
        if needs_auth:
            require((ROOT / "vendor/autoload.php").is_file(), "dependências Composer ausentes")
            shutil.copytree(ROOT / "vendor", app / "vendor")

        data = work / "private"
        database = data / "panel.sqlite3"
        data.mkdir(mode=0o700)
        os.chown(data, account.pw_uid, account.pw_gid)
        keys = work / "keys"
        keys.mkdir(mode=0o700)
        os.chown(keys, account.pw_uid, account.pw_gid)
        mfa_key = keys / "mfa.key"
        nginx_runtime = work / "nginx"
        nginx_runtime.mkdir(mode=0o750)
        os.chown(nginx_runtime, web.pw_uid, web.pw_gid)
        endpoint = work / "panel.sock"
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
            with socket.socket() as plain:
                plain.bind(("127.0.0.1", 0))
                http_port = plain.getsockname()[1]
        public = app / "src/public"
        fpm_pool = (ROOT / "installer/templates/vps-control-panel.fpm.conf").read_text()
        metrics = work / "metrics"
        metrics.mkdir(mode=0o700)
        os.chown(metrics, account.pw_uid, account.pw_gid)
        fpm_pool += f"\nenv[VPS_CONTROL_METRICS] = {metrics}/metrics.sqlite3\n"
        fpm_pool += f"env[VPS_CONTROL_HEALTH] = {metrics}/health.sqlite3\n"
        pool_file = work / "pool.conf"
        pool_file.write_text(fpm_pool.replace("@PANEL_FPM_SOCKET@", str(endpoint))
                             .replace("@PANEL_DATABASE@", str(database))
                             .replace("@PANEL_MFA_KEY@", str(mfa_key)))
        fpm_file = work / "fpm.conf"
        fpm_file.write_text(f"[global]\npid = {work}/fpm.pid\nerror_log = {work}/fpm.log\ninclude = {pool_file}\n")
        site = (ROOT / "installer/templates/vps-control-panel.nginx.conf").read_text()
        site = site.replace("@PANEL_HTTP_PORT@", str(port)).replace("@PANEL_PUBLIC@", str(public))
        site = site.replace("@PANEL_FPM_SOCKET@", str(endpoint))
        tls = None
        if needs_auth:
            cert, key, tls = local_tls(work, web)
            site = site.replace(f"listen 127.0.0.1:{port};",
                                f"listen 127.0.0.1:{port} ssl;\n"
                                f"    ssl_certificate {cert};\n    ssl_certificate_key {key};")
        if args.auth or args.dashboard_lite:
            site += (f"\nserver {{ listen 127.0.0.1:{http_port}; access_log off; "
                     """location = /healthz { return 200 '{"status":"ok"}'; } location / { return 404; } }""")
        nginx_file = work / "nginx.conf"
        paths = "\n".join(
            f"{directive}_temp_path {nginx_runtime}/{directive};"
            for directive in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi")
        )
        nginx_file.write_text(
            f"pid {nginx_runtime}/nginx.pid;\nerror_log stderr warn;\n"
            f"daemon off;\nmaster_process off;\nevents {{ worker_connections 16; }}\n"
            f"http {{ access_log off;\n{paths}\n{site}\n}}\n"
        )
        nginx_file.chmod(0o644)
        nginx = [NGINX, "-e", "stderr", "-p", f"{work}/", "-c", str(nginx_file)]
        web_credentials = {"user": web.pw_uid, "group": web.pw_gid, "extra_groups": []}
        subprocess.run([FPM, "-t", "-y", str(fpm_file)], check=True, timeout=8)
        subprocess.run([*nginx, "-t"], **web_credentials, check=True, timeout=8)

        with running([FPM, "-F", "-y", str(fpm_file)], work / "fpm.stderr") as fpm:
            wait_until(fpm, lambda: endpoint.is_socket())
            info = endpoint.stat()
            require(stat.S_IMODE(info.st_mode) == 0o600 and info.st_uid == web.pw_uid,
                    "permissão ou dono do socket FastCGI divergente")
            with running(nginx, work / "nginx.stderr", **web_credentials) as nginx_process:
                wait_until(nginx_process, lambda: tcp_ready(port))
                status, body, cache = local_http(port, "/healthz", tls=tls)
                require(status == 200 and json.loads(body) == {"status": "ok"} and cache == "no-store",
                        "a rota de saúde não retornou HTTP 200 com a resposta esperada")
                require(local_http(port, "/healthz", "POST", tls=tls)[0] == 405,
                        "a rota de saúde aceitou POST")
                for path in ("/", "/register", "/index.php", "/private/panel.sqlite3",
                             "/src/bin/create-first-admin.php", "/src/bin/recover-admin.php", "/keys/mfa.key",
                             "/vendor/autoload.php", "/database/migrations/001_initial_administrator.sql"):
                    require(local_http(port, path, tls=tls)[0] == 404, f"caminho inesperadamente público: {path}")
                child_ids = Path(f"/proc/{fpm.pid}/task/{fpm.pid}/children").read_text().split()
                require(any(
                    re.search(r"^Uid:\s+\d+\s+" + str(account.pw_uid) + r"\s",
                              Path(f"/proc/{pid}/status").read_text(), re.MULTILINE)
                    for pid in child_ids
                ), "o worker do pool não executou com o UID dedicado")
                if args.auth or args.dashboard_lite:
                    subprocess.run([RUNUSER, "-u", PANEL, "--", "/usr/bin/python3", "-I", "-B",
                                    str(ROOT/"tests/integration/health_smoke.py"), str(work), str(http_port),
                                    str(port), "full" if args.dashboard_lite else "short"], check=True, timeout=18)
                print("OK site em loopback, HTTP 200 e pool com UID dedicado.", flush=True)
                print("OK POST recusado e caminhos administrativos e privados sem rota pública.", flush=True)

                if not needs_auth:
                    require(local_http(port, "/login")[0] == 403, "login aceitou HTTP sem TLS")
                username = "admin-validacao"
                command = [RUNUSER, "--pty", "-u", PANEL, "--", PHP,
                           str(app / "src/bin/create-first-admin.php"), str(database), username]
                print("=== PRIMEIRO ADMINISTRADOR EM BANCO TEMPORÁRIO ===", flush=True)
                password = secrets.token_urlsafe(24)
                if args.ci or needs_auth:
                    scripted_password(command, password.encode("ascii"))
                else:
                    with open("/dev/tty", "rb", buffering=0) as terminal:
                        subprocess.run(command, stdin=terminal, check=True, timeout=270)
                verify_admin(command, database, username)
                require(stat.S_IMODE(database.stat().st_mode) == 0o600 and database.stat().st_uid == account.pw_uid,
                        "arquivo SQLite com modo ou proprietário divergente")
                print("OK SQLite privado, administrador único e hash Argon2id verificados.", flush=True)
                if needs_auth:
                    subprocess.run(
                        [RUNUSER, "-u", PANEL, "--", PHP, str(app / "src/bin/migrate-sessions.php"), str(database)],
                        check=True, timeout=10,
                    )
                    command = [RUNUSER, "-u", PANEL, "--", PHP, str(app / "src/bin/prepare-mfa.php"),
                               str(database), str(mfa_key)]
                    subprocess.run(command, check=True, timeout=10)
                    before_key = mfa_key.read_bytes()
                    subprocess.run(command, check=True, timeout=10, stdout=subprocess.DEVNULL)
                    require(mfa_key.read_bytes() == before_key, "nova preparação alterou a chave existente")
                    migrate = [RUNUSER, "-u", PANEL, "--", PHP, str(app / "src/bin/auth-security.php"), "migrate", str(database)]
                    subprocess.run(migrate, check=True, timeout=10)
                    subprocess.run(migrate, check=True, timeout=10, stdout=subprocess.DEVNULL)
                    if args.dashboard_lite:
                        sys.path.insert(0, str(Path(__file__).resolve().parent))
                        from dashboard_lite import measure

                        measure(port, tls, username, password, database, nginx_process.pid, fpm.pid)
                    elif args.measure_lite:
                        sys.path.insert(0, str(Path(__file__).resolve().parent))
                        from panel_auth_lite import measure_authentication

                        measure_authentication(port, tls, username, password, database, nginx_process.pid, fpm.pid)
                    else:
                        auth_flow(port, tls, username, password, app, database, mfa_key)
                        security_flow(port, tls, app, database)
                        verify_retention_units(work, app, database)

    require(configuration_state() == before, "configuração existente mudou durante o ensaio")
    require(service_state() == services, "um serviço existente mudou de estado ou PID")
    print("OK configurações e serviços existentes preservados; ambiente temporário removido.", flush=True)
    if args.dashboard_lite:
        print("RESULTADO: medição Lite do dashboard concluída em HTTPS.", flush=True)
    elif args.measure_lite:
        print("RESULTADO: medição Lite de autenticação concluída em HTTPS.", flush=True)
    elif args.auth:
        print("RESULTADO: dashboard, alertas e autenticação validados em HTTPS.", flush=True)
    else:
        print("RESULTADO: base do painel e bootstrap validados.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"FALHA: {error}") from None
