"""Exercise a DEV site with temporary Nginx and PHP-FPM, touching only /run."""

import contextlib
import grp
import http.client
import os
from pathlib import Path
import pwd
import socket
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer/debian"))
from provision_site_account import manifest_path, read_manifest, state_lock, verify
from site_specs import SiteSpec
from site_hosting_plan import plan as hosting_plan

NGINX = "/usr/sbin/nginx"
FPM = "/usr/sbin/php-fpm8.4"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def replace_once(source, old, new):
    require(source.count(old) == 1, "modelo de configuração divergente")
    return source.replace(old, new, 1)


@contextlib.contextmanager
def running(command, log, **kwargs):
    with log.open("w+") as output:
        process = subprocess.Popen(command, stdout=output, stderr=output, **kwargs)
        try:
            yield process
        except BaseException:
            output.seek(0)
            print(output.read(3000), file=sys.stderr)
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def wait(process, ready):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        require(process.poll() is None, "processo temporário encerrou")
        if ready():
            return
        time.sleep(0.1)
    raise RuntimeError("processo temporário não ficou pronto")


def tcp_ready(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def service_state():
    if Path('/proc/1/comm').read_text().strip() != 'systemd':
        return ()
    units = ("nginx.service", "php8.4-fpm.service", "vps-control-panel-web.service",
             "vps-control-panel-fpm.service")
    return tuple(subprocess.check_output(["/usr/bin/systemctl", "show", unit,
                                         "-p", "ActiveState", "-p", "MainPID"], timeout=5)
                 for unit in units)


def main():
    require(os.geteuid() == 0, "requer sudo")
    require(all(Path(path).is_file() for path in (NGINX, FPM)), "Nginx ou PHP-FPM ausente")
    slug = "fase4a"
    lock = state_lock()
    try:
        record = read_manifest(manifest_path(slug))
        site = SiteSpec(slug, record["domain"], local=True)
        require(site.domain == "fase4a.test", "reserva DEV inesperada")
        verify(site, record)
    finally:
        os.close(lock)
    user = pwd.getpwnam(site.user)
    web = pwd.getpwnam("www-data")
    web_gid = grp.getgrnam("www-data").gr_gid
    before = service_state()
    with tempfile.TemporaryDirectory(prefix="vps-site-runtime-", dir="/run") as folder:
        work = Path(folder)
        work.chmod(0o755)
        public = work / "public"
        public.mkdir(mode=0o750)
        os.chown(public, user.pw_uid, web_gid)
        script = public / "index.php"
        script.write_text("<?php file_put_contents(__DIR__ . '/owner.probe', 'x'); echo 'site ready';\n")
        os.chown(script, user.pw_uid, web_gid)
        script.chmod(0o640)
        private = work / "data"
        private.mkdir(mode=0o700)
        os.chown(private, user.pw_uid, user.pw_gid)
        counter = public / "counter.php"
        counter.write_text("<?php $db=new PDO('sqlite:'.__DIR__.'/../data/counter.sqlite3'); "
                           "$db->exec('CREATE TABLE IF NOT EXISTS counter(value INTEGER NOT NULL)'); "
                           "$db->exec('INSERT INTO counter VALUES(1)'); "
                           "echo $db->query('SELECT COUNT(*) FROM counter')->fetchColumn();")
        os.chown(counter, user.pw_uid, web_gid)
        counter.chmod(0o640)
        for name, content in (("demo.html", "<p>site static</p>"), ("style.css", "body{color:#123}"),
                              (".private.php", "<?php echo 'must not run';")):
            asset = public / name
            asset.write_text(content, encoding="utf-8")
            os.chown(asset, user.pw_uid, web_gid)
            asset.chmod(0o640)
        runtime = work / "nginx"
        runtime.mkdir(mode=0o750)
        os.chown(runtime, web.pw_uid, web.pw_gid)
        endpoint = work / "site.sock"
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]
        pool = replace_once(site.fpm_pool(), site.socket, str(endpoint))
        pool = replace_once(pool, site.root, str(public))
        pool = replace_once(pool, site.data_root, str(private))
        pool_file = work / "pool.conf"
        pool_file.write_text(pool)
        fpm_file = work / "fpm.conf"
        fpm_file.write_text(f"[global]\npid = {work}/fpm.pid\nerror_log = {work}/fpm.log\ninclude = {pool_file}\n")
        server = replace_once(site.nginx_http(), "listen 127.0.0.1:8080;", f"listen 127.0.0.1:{port};")
        server = replace_once(server, site.root, str(public))
        server = replace_once(server, site.socket, str(endpoint))
        # The actual generated public template is exercised exclusively on the
        # isolated loopback port, with synthetic DNS evidence.
        public_site = SiteSpec(site.slug, "fixture.example.com")
        domains = [public_site.domain, "www.fixture.example.com"]
        dns = {name: {"domain": name, "A": {"status": "resolvido", "addresses": ["8.8.8.8"]},
                      "AAAA": {"status": "sem_registro", "addresses": []}} for name in domains}
        candidate = hosting_plan(public_site, domains, {"8.8.8.8"}, dns, set())
        virtualhosts = candidate["files"]["etc/nginx/sites-available/vps-site-" + site.slug + ".conf"]
        require(virtualhosts.count("listen 80;") == 2, "listeners publicos inesperados")
        virtualhosts = virtualhosts.replace("listen 80;", f"listen 127.0.0.1:{port};")
        virtualhosts = virtualhosts.replace(site.root, str(public)).replace(site.socket, str(endpoint))
        server += "\n" + virtualhosts
        nginx_file = work / "nginx.conf"
        paths = "\n".join(f"{kind}_temp_path {runtime}/{kind};" for kind in
                          ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
        nginx_file.write_text(f"pid {runtime}/nginx.pid;\nerror_log stderr warn;\n"
                              "daemon off;\nmaster_process off;\nevents { worker_connections 16; }\n"
                              f"http {{ access_log off;\n{paths}\n{server}\n}}\n")
        fpm_command = [FPM, "-F", "-y", str(fpm_file)]
        nginx_command = [NGINX, "-e", "stderr", "-p", f"{work}/", "-c", str(nginx_file)]
        web_credentials = {"user": web.pw_uid, "group": web.pw_gid, "extra_groups": []}
        subprocess.run([FPM, "-t", "-y", str(fpm_file)], check=True, timeout=8,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([*nginx_command, "-t"], check=True, timeout=8, **web_credentials,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with running(fpm_command, work / "fpm.stderr") as fpm:
            wait(fpm, endpoint.is_socket)
            info = endpoint.stat()
            require(stat.S_IMODE(info.st_mode) == 0o600 and info.st_uid == web.pw_uid,
                    "socket FastCGI inseguro")
            with running(nginx_command, work / "nginx.stderr", **web_credentials) as nginx:
                wait(nginx, lambda: tcp_ready(port))
                request = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    request.request("GET", "/index.php", headers={"Host": site.domain})
                    response = request.getresponse()
                    body = response.read(100)
                    require(response.status == 200 and body == b"site ready",
                            "resposta PHP inesperada")
                finally:
                    request.close()
                for domain in domains:
                    for asset, expected_status, expected_body in (
                        ("/index.php", 200, b"site ready"),
                        ("/demo.html", 200, b"<p>site static</p>"),
                        ("/style.css", 200, b"body{color:#123}"),
                        ("/.private.php", 403, None),
                    ):
                        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        try:
                            connection.request("GET", asset, headers={"Host": domain})
                            result = connection.getresponse()
                            data = result.read(4096)
                            require(result.status == expected_status, f"resposta inesperada: {domain} {asset}")
                            if expected_body is not None:
                                require(data == expected_body, "arquivo ou PHP divergente")
                            else:
                                require(b"must not run" not in data, "arquivo privado executado")
                        finally:
                            connection.close()
                for index, domain in enumerate(domains, 1):
                    connection=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                    try:
                        connection.request("GET","/counter.php",headers={"Host":domain})
                        response=connection.getresponse()
                        require(response.status==200 and response.read(100)==str(index).encode(),
                                "SQLite counter did not persist across aliases")
                    finally:
                        connection.close()
                require((private/"counter.sqlite3").stat().st_uid==user.pw_uid,
                        "SQLite file owned by unexpected account")
                marker = public / "owner.probe"
                require(marker.is_file() and marker.stat().st_uid == user.pw_uid,
                        "PHP não executou sob UID do site")
                print("OK HTTP 200 no virtual host temporário; PHP executou sob UID dedicado.", flush=True)
    require(service_state() == before, "serviço permanente mudou durante o ensaio")
    print("RESULTADO: Nginx e PHP-FPM temporários validados; configurações e serviços permanentes preservados.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"FALHA: {error}")
