"""Run an isolated Nginx/FPM and first-administrator smoke test on Debian 13."""

import argparse
import errno
import grp
import http.client
import json
import os
import pty
import pwd
import re
import select
import shutil
import signal
import socket
import sqlite3
import stat
import subprocess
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
    "src/app/AdministratorBootstrap.php",
    "src/bin/create-first-admin.php",
    "src/public/index.php",
    "database/migrations/001_initial_administrator.sql",
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def service_state():
    units = ("nginx", "php8.4-fpm", "vps-control-agent.socket")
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


def local_http(port, path, method="GET"):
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


def scripted_bootstrap(command):
    """Use a PTY and a synthetic password only in the disposable CI job."""
    password = b"synthetic disposable bootstrap phrase"
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(command[0], command)

    expected = [b"Senha do primeiro administrador:", b"Confirme a senha:"]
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
            raise RuntimeError("timeout aguardando bootstrap interativo")
        _, status = os.waitpid(pid, 0)
        exited = True
        require(not expected and os.waitstatus_to_exitcode(status) == 0
                and b"OK primeiro administrador criado." in transcript,
                "o bootstrap interativo não terminou com sucesso: "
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ci", action="store_true", help="usa uma senha sintética em PTY isolado")
    args = parser.parse_args()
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

        data = work / "private"
        data.mkdir(mode=0o700)
        os.chown(data, account.pw_uid, account.pw_gid)
        nginx_runtime = work / "nginx"
        nginx_runtime.mkdir(mode=0o750)
        os.chown(nginx_runtime, web.pw_uid, web.pw_gid)
        endpoint = work / "panel.sock"
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
        public = app / "src/public"
        fpm_pool = (ROOT / "installer/templates/vps-control-panel.fpm.conf").read_text()
        pool_file = work / "pool.conf"
        pool_file.write_text(fpm_pool.replace("@PANEL_FPM_SOCKET@", str(endpoint)))
        fpm_file = work / "fpm.conf"
        fpm_file.write_text(f"[global]\npid = {work}/fpm.pid\nerror_log = {work}/fpm.log\ninclude = {pool_file}\n")
        site = (ROOT / "installer/templates/vps-control-panel.nginx.conf").read_text()
        site = site.replace("@PANEL_HTTP_PORT@", str(port)).replace("@PANEL_PUBLIC@", str(public))
        site = site.replace("@PANEL_FPM_SOCKET@", str(endpoint))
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
                status, body, cache = local_http(port, "/healthz")
                require(status == 200 and json.loads(body) == {"status": "ok"} and cache == "no-store",
                        "a rota de saúde não retornou HTTP 200 com a resposta esperada")
                require(local_http(port, "/healthz", "POST")[0] == 405,
                        "a rota de saúde aceitou POST")
                for path in ("/", "/admin", "/register", "/index.php", "/private/panel.sqlite3",
                             "/src/bin/create-first-admin.php", "/database/migrations/001_initial_administrator.sql"):
                    require(local_http(port, path)[0] == 404, f"caminho inesperadamente público: {path}")
                child_ids = Path(f"/proc/{fpm.pid}/task/{fpm.pid}/children").read_text().split()
                require(any(
                    re.search(r"^Uid:\s+\d+\s+" + str(account.pw_uid) + r"\s",
                              Path(f"/proc/{pid}/status").read_text(), re.MULTILINE)
                    for pid in child_ids
                ), "o worker do pool não executou com o UID dedicado")
                print("OK site em loopback, HTTP 200 e pool com UID dedicado.", flush=True)
                print("OK POST recusado e caminhos administrativos e privados sem rota pública.", flush=True)

                database = data / "panel.sqlite3"
                username = "admin-validacao"
                command = [RUNUSER, "--pty", "-u", PANEL, "--", PHP,
                           str(app / "src/bin/create-first-admin.php"), str(database), username]
                print("=== PRIMEIRO ADMINISTRADOR EM BANCO TEMPORÁRIO ===", flush=True)
                if args.ci:
                    scripted_bootstrap(command)
                else:
                    with open("/dev/tty", "rb", buffering=0) as terminal:
                        subprocess.run(command, stdin=terminal, check=True, timeout=270)
                verify_admin(command, database, username)
                require(stat.S_IMODE(database.stat().st_mode) == 0o600 and database.stat().st_uid == account.pw_uid,
                        "arquivo SQLite com modo ou proprietário divergente")
                print("OK SQLite privado, administrador único e hash Argon2id verificados.", flush=True)

    require(configuration_state() == before, "configuração existente mudou durante o ensaio")
    require(service_state() == services, "um serviço existente mudou de estado ou PID")
    print("OK configurações e serviços existentes preservados; ambiente temporário removido.", flush=True)
    print("RESULTADO: base do painel e bootstrap validados.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
        raise SystemExit(f"FALHA: {error}") from None
