"""Install and verify the isolated administrative panel on Debian 13 DEV."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import http.client
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2]
TEMPLATES = SOURCE / "installer/templates"
NGINX = "/usr/sbin/nginx"
FPM = "/usr/sbin/php-fpm8.4"
PHP = "/usr/bin/php8.4"
OPENSSL = "/usr/bin/openssl"
RUNUSER = "/usr/sbin/runuser"
PANEL = "vps-control-panel"
APP = Path("/opt/vps-control-panel")
CONFIG = Path("/etc/vps-control-panel")
DATA = Path("/var/lib/vps-control-panel")
UNIT_DIR = Path("/etc/systemd/system")
FPM_UNIT = "vps-control-panel-fpm.service"
WEB_UNIT = "vps-control-panel-web.service"
PRUNE_UNIT = "vps-control-audit-prune.service"
TIMER_UNIT = "vps-control-audit-prune.timer"
HOSTING_UNITS = ("vps-control-hosting-worker.service", "vps-control-hosting-worker.timer")
FIREWALL_STATUS_UNITS = ("vps-control-firewall-status.service","vps-control-firewall-status.timer")
SITE_BACKUP_UNITS = ("vps-control-site-backup-worker.service","vps-control-site-backup-worker.timer")
SITE_LOG_UNITS = ("vps-control-site-log-worker.service","vps-control-site-log-worker.timer")
MONITORS = ("vps-control-metrics", "vps-control-health", "vps-control-backups", "vps-control-python-worker", "vps-control-component-worker", "vps-control-site-data-worker", "vps-control-hosting-worker", "vps-control-firewall-status", "vps-control-site-backup-worker","vps-control-site-log-worker")
MONITOR_SERVICES = tuple(name + ".service" for name in MONITORS)
MONITOR_TIMERS = tuple(name + ".timer" for name in MONITORS)
UNITS = (FPM_UNIT, WEB_UNIT, PRUNE_UNIT, TIMER_UNIT, *MONITOR_SERVICES, *MONITOR_TIMERS)
INDEPENDENT_UNITS = ("nginx.service", "php8.4-fpm.service", "ssh.service", "vps-control-agent.socket")
PORT = 18443
FPM_RUNTIME = Path("/run/vps-control-panel-fpm")
WEB_RUNTIME = Path("/run/vps-control-panel-web")


def select_installed_units():
    """Older managed releases have no backup service, timer or key."""
    global UNITS, MONITOR_SERVICES, MONITOR_TIMERS
    manifest = CONFIG / "release.json"
    if not os.path.lexists(manifest):
        return
    for path, kind in ((CONFIG, stat.S_ISDIR), (manifest, stat.S_ISREG)):
        info = path.lstat()
        require(kind(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
                "metadados da instalação inseguros")
    registered = set(json.loads(manifest.read_text())["units"])
    optional = {"vps-control-backups.service", "vps-control-backups.timer", "vps-control-python-worker.service", "vps-control-python-worker.timer", "vps-control-component-worker.service", "vps-control-component-worker.timer", "vps-control-site-data-worker.service", "vps-control-site-data-worker.timer", *HOSTING_UNITS, *FIREWALL_STATUS_UNITS, *SITE_BACKUP_UNITS, *SITE_LOG_UNITS}
    require(set(UNITS)-optional <= registered <= set(UNITS), "conjunto de unidades incompatível")
    require(not (registered & set(HOSTING_UNITS)) or set(HOSTING_UNITS) <= registered, "par de hospedagem incompleto")
    require(not (registered & set(FIREWALL_STATUS_UNITS)) or set(FIREWALL_STATUS_UNITS) <= registered, "par de diagnóstico firewall incompleto")
    require(not (registered & set(SITE_BACKUP_UNITS)) or set(SITE_BACKUP_UNITS) <= registered, "par de backup isolado incompleto")
    require(not (registered & set(SITE_LOG_UNITS)) or set(SITE_LOG_UNITS) <= registered, "par de logs isolados incompleto")
    if registered != set(UNITS):
        require(not any(os.path.lexists(UNIT_DIR / name) for name in optional - registered),
                "unidade de backup sem registro")
        UNITS = tuple(name for name in UNITS if name in registered)
        MONITOR_SERVICES = tuple(name for name in MONITOR_SERVICES if name in registered)
        MONITOR_TIMERS = tuple(name for name in MONITOR_TIMERS if name in registered)
        print("Instalação anterior sem backup agendado. Mantendo o conjunto de unidades registrado.")


def run(*arguments, **options):
    return subprocess.run([str(value) for value in arguments], check=True, timeout=options.pop("timeout", 30), **options)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def render(name, mapping):
    contents = (TEMPLATES / name).read_text(encoding="utf-8")
    for key, value in mapping.items():
        contents = contents.replace(f"@{key}@", str(value))
    require(not re.search(r"@[A-Z0-9_]+@", contents), f"parâmetro ausente em {name}")
    return contents


def write_new(path, content, mode=0o644):
    with path.open("x", encoding="utf-8") as output:
        output.write(content)
    path.chmod(mode)


def init_tls(config, web):
    tls = config / "tls"
    tls.mkdir(mode=0o755)
    with tempfile.TemporaryDirectory(prefix="vps-panel-ca-", dir="/run") as directory:
        scratch = Path(directory)
        ca_key = scratch / "ca.key"
        ca = tls / "ca.crt"
        key = tls / "server.key"
        csr = scratch / "server.csr"
        extensions = scratch / "server.cnf"
        write_new(extensions, "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
                  "extendedKeyUsage=serverAuth\nsubjectAltName=IP:127.0.0.1,DNS:localhost\n")
        with open(os.devnull, "wb") as quiet:
            run(OPENSSL, "req", "-x509", "-newkey", "rsa:3072", "-noenc", "-days", "365", "-sha256",
                "-subj", "/CN=VPS Control DEV Loopback CA", "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", ca_key, "-out", ca, stderr=quiet)
            run(OPENSSL, "req", "-new", "-newkey", "rsa:2048", "-noenc", "-subj", "/CN=localhost",
                "-keyout", key, "-out", csr, stderr=quiet)
        run(OPENSSL, "x509", "-req", "-in", csr, "-CA", ca, "-CAkey", ca_key, "-CAserial", scratch / "ca.srl", "-CAcreateserial",
            "-days", "365", "-sha256", "-extfile", extensions, "-out", tls / "server.crt")
        run(OPENSSL, "verify", "-purpose", "sslserver", "-verify_ip", "127.0.0.1", "-CAfile", ca, tls / "server.crt")
    os.chown(key, 0, web.pw_gid)
    key.chmod(0o640)
    for certificate in (ca, tls / "server.crt"):
        certificate.chmod(0o644)


def create_files(app, config, data, units, fpm_runtime, web_runtime, web):
    socket_path = fpm_runtime / "panel.sock"
    database = data / "panel.sqlite3"
    write_new(config / "pool.conf", render("vps-control-panel.fpm.conf", {
        "PANEL_FPM_SOCKET": socket_path, "PANEL_DATABASE": database, "PANEL_MFA_KEY": config / "mfa/mfa.key",
    }))
    write_new(config / "fpm.conf", f"[global]\npid = {fpm_runtime}/fpm.pid\nerror_log = {fpm_runtime}/error.log\n"
              f"include = {config}/pool.conf\n")
    site = render("vps-control-panel.nginx.conf", {
        "PANEL_HTTP_PORT": PORT, "PANEL_PUBLIC": app / "src/public", "PANEL_FPM_SOCKET": socket_path,
    }).replace(f"listen 127.0.0.1:{PORT};", f"listen 127.0.0.1:{PORT} ssl;")
    write_new(config / "site.conf", site)
    temp_paths = "\n".join(f"{module}_temp_path {web_runtime}/{module};"
                           for module in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
    write_new(config / "nginx.conf", f"pid {web_runtime}/nginx.pid;\ndaemon off;\nmaster_process off;\n"
              "error_log stderr warn;\nevents { worker_connections 64; }\nhttp {\naccess_log off;\n"
              f"{temp_paths}\nssl_protocols TLSv1.2 TLSv1.3;\nssl_certificate {config}/tls/server.crt;\n"
              f"ssl_certificate_key {config}/tls/server.key;\ninclude {config}/site.conf;\n}}\n")
    base = "NoNewPrivileges=yes\nPrivateTmp=yes\nPrivateDevices=yes\nProtectHome=yes\nProtectSystem=strict\nUMask=0077\n"
    write_new(units / FPM_UNIT, f"[Unit]\nDescription=VPS Control DEV PHP-FPM\n[Service]\nType=exec\n"
              f"RuntimeDirectory={fpm_runtime.name}\nRuntimeDirectoryMode=0755\n"
              f"ExecStart={FPM} -F -y {config}/fpm.conf\nRestart=on-failure\n{base}"
              f"ReadWritePaths={data}\nInaccessiblePaths=-/var/lib/vps-control-backups\nRestrictAddressFamilies=AF_UNIX\n")
    write_new(units / WEB_UNIT, f"[Unit]\nDescription=VPS Control DEV HTTPS\nRequires={FPM_UNIT}\nAfter={FPM_UNIT}\n"
              f"[Service]\nType=exec\nUser={web.pw_name}\nGroup=www-data\nRuntimeDirectory={web_runtime.name}\n"
              f"ExecStart={NGINX} -e stderr -p {web_runtime}/ -c {config}/nginx.conf\nRestart=on-failure\n{base}"
              "RestrictAddressFamilies=AF_UNIX AF_INET\nCapabilityBoundingSet=\n[Install]\nWantedBy=multi-user.target\n")
    for unit in (*MONITOR_SERVICES, *MONITOR_TIMERS):
        write_new(units / unit, render(unit, {}))
    for unit in (PRUNE_UNIT, TIMER_UNIT):
        write_new(units / unit, render(unit, {"PANEL_APP": app, "PANEL_DATABASE": database, "PANEL_DATABASE_DIRECTORY": data}))


def systemctl(*args, **options):
    return run("/usr/bin/systemctl", *args, **options)


def existing_state():
    services = systemctl("show", "-p", "MainPID,ActiveState", *INDEPENDENT_UNITS, capture_output=True).stdout
    files = {}
    for root in ("/etc/nginx", "/etc/php/8.4/fpm", "/etc/ssh", "/etc/vps-control"):
        for path in Path(root).rglob("*"):
            if path.is_symlink():
                files[path] = os.readlink(path)
            elif path.is_file():
                with path.open("rb") as source:
                    files[path] = hashlib.file_digest(source, "sha256").hexdigest()
    return services, files


def preflight():
    require(Path("/proc/1/comm").read_text().strip() == "systemd", "execute na VM Debian com systemd")
    release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    require(release.get("ID", "").strip('"') == "debian" and release.get("VERSION_ID", "").strip('"') == "13",
            "instalação destinada ao Debian 13")
    for binary in (NGINX, FPM, PHP, OPENSSL, RUNUSER):
        require(Path(binary).is_file(), f"dependência indisponível {binary}")
    run(PHP, "-r", 'exit(extension_loaded("sodium") && extension_loaded("pdo_sqlite") ? 0 : 1);')
    for path in (APP, CONFIG, DATA, *(Path("/var/lib") / name for name in MONITORS), *(UNIT_DIR / unit for unit in UNITS),
                 FPM_RUNTIME, WEB_RUNTIME):
        require(not os.path.lexists(path), f"destino ocupado {path}. Preserve o conteúdo e avalie antes de repetir")
    for unit in UNITS:
        state = subprocess.run(["/usr/bin/systemctl", "show", "-p", "LoadState", "--value", unit],
                               capture_output=True, text=True, timeout=10)
        require(state.stdout.strip() == "not-found", f"unidade já definida {unit}")
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", PORT))
    require(pwd.getpwnam(PANEL).pw_uid != 0 and pwd.getpwnam("www-data").pw_uid != pwd.getpwnam(PANEL).pw_uid,
            "contas dedicadas da Fase 01 indisponíveis")


def syntax_check(config, units, fpm_runtime, web_runtime, web):
    with contextlib.ExitStack() as cleanup:
        for directory, mode in ((fpm_runtime, 0o755), (web_runtime, 0o700)):
            directory.mkdir(mode=mode)
            cleanup.callback(shutil.rmtree, directory)
        os.chown(web_runtime, web.pw_uid, web.pw_gid)
        run(FPM, "-t", "-y", config / "fpm.conf")
        run(RUNUSER, "-u", web.pw_name, "--", NGINX, "-t", "-e", "stderr", "-p", f"{web_runtime}/", "-c", config / "nginx.conf")
        run("/usr/bin/systemd-analyze", "verify", *(units / unit for unit in UNITS))


def bootstrap(username):
    prefix = (RUNUSER, "-u", PANEL, "--", PHP)
    database = DATA / "panel.sqlite3"
    with open("/dev/tty", "rb", buffering=0) as terminal:
        run(RUNUSER, "--pty", "-u", PANEL, "--", PHP, APP / "src/bin/create-first-admin.php", database, username,
            stdin=terminal, timeout=270)
    run(*prefix, APP / "src/bin/migrate-sessions.php", database)
    run(*prefix, APP / "src/bin/prepare-mfa.php", database, CONFIG / "mfa/mfa.key")
    run(*prefix, APP / "src/bin/auth-security.php", "migrate", database)
    run(*prefix, APP / "src/bin/sites-inventory.php", "migrate", database)


def listeners():
    return run("/usr/bin/ss", "-H", "-ltn", f"sport = :{PORT}", capture_output=True, text=True).stdout.splitlines()


def verify():
    for unit in (FPM_UNIT, WEB_UNIT, TIMER_UNIT, *MONITOR_TIMERS):
        systemctl("is-active", "--quiet", unit)
    for unit in (WEB_UNIT, TIMER_UNIT, *MONITOR_TIMERS):
        systemctl("is-enabled", "--quiet", unit)
    sockets = listeners()
    require(len(sockets) == 1 and sockets[0].split()[3] == f"127.0.0.1:{PORT}", "listener divergente do loopback")
    context = ssl.create_default_context(cafile=str(CONFIG / "tls/ca.crt"))
    for path, status in (("/healthz", 200), ("/login", 200), ("/admin", 303), ("/private/panel.sqlite3", 404),
                         ("/tls/server.key", 404)):
        with contextlib.closing(http.client.HTTPSConnection("127.0.0.1", PORT, context=context, timeout=5)) as client:
            client.request("GET", path)
            require(client.getresponse().status == status, f"resposta HTTPS inesperada em {path}")
    run(OPENSSL, "x509", "-in", CONFIG / "tls/ca.crt", "-noout", "-fingerprint", "-sha256")
    systemctl("list-timers", "--all", "--no-pager", TIMER_UNIT, *MONITOR_TIMERS)
    print("RESULTADO: painel HTTPS em loopback e timer ativos.", flush=True)


def stop_panel():
    systemctl("disable", "--now", *MONITOR_TIMERS, TIMER_UNIT, WEB_UNIT)
    systemctl("stop", *MONITOR_SERVICES, PRUNE_UNIT, FPM_UNIT)


def prepare_hosting_state():
    if not set(HOSTING_UNITS) <= set(UNITS):
        return
    # The sandboxed root worker cannot create new top-level directories
    # in /var/lib. Never change existing modes, ownership or contents.
    parent = Path("/var/lib")
    info = parent.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
            "diretório de estado inseguro")
    acme = parent/"vps-control-acme"
    if not os.path.lexists(acme):
        acme.mkdir(mode=0o755)
        acme.chmod(0o755)
    info = acme.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o755, "webroot ACME inseguro")
    for path in (parent/"vps-control-sites", parent/"vps-control-hosting"):
        if not os.path.lexists(path):
            path.mkdir(mode=0o700)
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0
                and stat.S_IMODE(info.st_mode) == 0o700, "estado de hospedagem inseguro")


def activate():
    prepare_hosting_state()
    if set(HOSTING_UNITS) <= set(UNITS):
        # -I excludes the script directory during standalone reactivation.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from cloudflare_ingress import initialize
        initialize()
    systemctl("enable", "--now", WEB_UNIT)
    for _ in range(50):
        try:
            if (FPM_RUNTIME / "panel.sock").is_socket():
                with socket.create_connection(("127.0.0.1", PORT), timeout=0.2):
                    break
        except OSError:
            pass
        time.sleep(0.1)
    else:
        log = FPM_RUNTIME / "error.log"
        if log.is_file():
            print(log.read_text(encoding="utf-8", errors="replace")[-3000:], file=sys.stderr, flush=True)
        raise RuntimeError("socket PHP-FPM ou listener HTTPS não ficou pronto")
    systemctl("start", PRUNE_UNIT, *MONITOR_SERVICES)
    systemctl("enable", "--now", TIMER_UNIT, *MONITOR_TIMERS)
    verify()


def install(username):
    require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{2,63}", username), "nome de administrador inválido")
    preflight()
    before = existing_state()
    panel, web = pwd.getpwnam(PANEL), pwd.getpwnam("www-data")
    require((SOURCE / "vendor/autoload.php").is_file(), "dependências Composer ausentes no pacote")
    with open("/dev/tty", "rb", buffering=0):
        pass
    with contextlib.ExitStack() as cleanup:
        for root, mode in ((APP, 0o755), (CONFIG, 0o755), (DATA, 0o700)):
            root.mkdir(mode=mode)
            cleanup.callback(shutil.rmtree, root)
        (CONFIG / "mfa").mkdir(mode=0o700)
        for root in (DATA, CONFIG / "mfa"):
            os.chown(root, panel.pw_uid, panel.pw_gid)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import panel_release
        panel_release.stage(SOURCE, APP)
        backup_key = CONFIG / "backup.key"
        with os.fdopen(os.open(backup_key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as key:
            key.write(os.urandom(32))
        init_tls(CONFIG, web)
        with tempfile.TemporaryDirectory(prefix="vps-panel-units-", dir="/run") as directory:
            candidates = Path(directory)
            create_files(APP, CONFIG, DATA, candidates, FPM_RUNTIME, WEB_RUNTIME, web)
            syntax_check(CONFIG, candidates, FPM_RUNTIME, WEB_RUNTIME, web)
            bootstrap(username)
            for unit in UNITS:
                destination = UNIT_DIR / unit
                write_new(destination, (candidates / unit).read_text(encoding="utf-8"))
                cleanup.callback(destination.unlink)
        panel_release.publish_manifest(CONFIG / "release.json",
                                       panel_release.record(APP, [UNIT_DIR / unit for unit in UNITS]))
        cleanup.pop_all()
    systemctl("daemon-reload")
    try:
        activate()
        require(existing_state() == before, "o estado de um serviço existente mudou durante a ativação")
    except (Exception, KeyboardInterrupt):
        stop_panel()
        raise
    print("OK serviços existentes preservados. CA pública em /etc/vps-control-panel/tls/ca.crt.", flush=True)


def check_templates():
    web = pwd.getpwnam("www-data")
    with tempfile.TemporaryDirectory(prefix="vps-panel-config-", dir="/run") as directory:
        root = Path(directory)
        root.chmod(0o755)
        config, data, units = (root / name for name in ("config", "data", "units"))
        for path in (config, data, units):
            path.mkdir()
        init_tls(config, web)
        create_files(SOURCE, config, data, units, root / "fpm", root / "web", web)
        syntax_check(config, units, root / "fpm", root / "web", web)
        # journald provides a stream socket as stderr. A configuration test with a pipe misses this failure.
        runtime = root / "fpm"
        runtime.mkdir(mode=0o755)
        receiver, sender = socket.socketpair()
        with receiver, sender, subprocess.Popen([FPM, "-F", "-y", str(config / "fpm.conf")], stderr=sender) as process:
            try:
                for _ in range(50):
                    if (runtime / "panel.sock").is_socket():
                        break
                    require(process.poll() is None, "PHP-FPM encerrou com stderr conectado a socket Unix")
                    time.sleep(0.1)
                else:
                    raise RuntimeError("PHP-FPM não abriu o socket com stderr conectado a socket Unix")
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        raise
        require((runtime / "error.log").is_file(), "PHP-FPM não criou o log dedicado")
    print("OK certificados, configurações, unidades e partida do PHP-FPM com stderr em socket Unix.", flush=True)


def repair_fpm_log():
    for unit in UNITS:
        fragment = systemctl("show", "-p", "FragmentPath", "--value", unit, capture_output=True, text=True)
        require(fragment.stdout.strip() == str(UNIT_DIR / unit), f"unidade dedicada ausente ou divergente {unit}")
    path = CONFIG / "fpm.conf"
    info = path.lstat()
    require(path.resolve() == path and stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1,
            "arquivo de configuração do PHP-FPM dedicado divergente")
    content = path.read_text(encoding="utf-8")
    previous = "\nerror_log = /proc/self/fd/2\n"
    corrected = f"\nerror_log = {FPM_RUNTIME}/error.log\n"
    active = subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", WEB_UNIT], timeout=10)
    if corrected in content and active.returncode == 0:
        verify()
        return
    failed_units = []
    for unit in (FPM_UNIT, WEB_UNIT):
        state = systemctl("show", "-p", "ActiveState", "--value", unit, capture_output=True, text=True)
        require(state.stdout.strip() in ("inactive", "failed"), f"unidade dedicada em uso {unit}")
        if state.stdout.strip() == "failed":
            failed_units.append(unit)
    if corrected not in content:
        require(content.count(previous) == 1, "diretiva de log diferente da versão que precisa de reparo")
        candidate = content.replace(previous, corrected, 1)
        with tempfile.TemporaryDirectory(prefix=".fpm-repair-", dir=CONFIG) as directory:
            replacement = Path(directory) / "fpm.conf"
            write_new(replacement, candidate, stat.S_IMODE(info.st_mode))
            backup = CONFIG / "fpm.conf.before-log-fix"
            if os.path.lexists(backup):
                require(backup.is_file() and not backup.is_symlink() and backup.read_text(encoding="utf-8") == content,
                        "cópia de segurança existente divergente")
            else:
                write_new(backup, content, stat.S_IMODE(info.st_mode))
            os.replace(replacement, path)
        print(f"OK configuração de log corrigida. Cópia anterior em {backup}.", flush=True)
    before = existing_state()
    if failed_units:
        systemctl("reset-failed", *failed_units)
    try:
        activate()
        require(existing_state() == before, "o estado de um serviço existente mudou durante a reativação")
    except (Exception, KeyboardInterrupt):
        stop_panel()
        raise
    print("OK serviços existentes preservados. CA pública em /etc/vps-control-panel/tls/ca.crt.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check-templates", "install", "verify", "deactivate", "reactivate", "repair-fpm-log"))
    parser.add_argument("--admin", default="admin-vps-dev")
    args = parser.parse_args()
    require(os.geteuid() == 0, "execute com sudo apenas na VM autorizada")
    os.umask(0o022)
    with open("/run/lock/vps-control-panel-dev.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action not in ("check-templates", "install"):
            select_installed_units()
        if args.action == "check-templates":
            check_templates()
        elif args.action == "install":
            install(args.admin)
        elif args.action == "verify":
            verify()
        elif args.action == "repair-fpm-log":
            repair_fpm_log()
        elif args.action == "deactivate":
            stop_panel()
            require(not listeners(), "a porta do painel ainda está em escuta")
            print("OK painel e timer desativados. Dados e configurações preservados.", flush=True)
        else:
            try:
                activate()
            except (Exception, KeyboardInterrupt):
                stop_panel()
                raise


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, KeyError, ssl.SSLError, subprocess.SubprocessError, ValueError) as error:
        print(f"FALHA: {error}", file=sys.stderr)
        sys.exit(1)
