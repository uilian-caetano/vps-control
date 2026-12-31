"""Permanent dashboard for the Debian 13 DEV installation with local QR enrollment."""
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2]
APP = Path("/opt/vps-control-panel")
UNITS = Path("/etc/systemd/system")
STATE = Path("/var/lib/vps-control-metrics")
BACKUP = Path("/var/backups/vps-control-dashboard-000015")
ROUTE = APP / "src/routes/auth.php"
LEGACY = "3017b45323b658c90f9e6634327125b2fd3d93aff08774ffb07397d3ddc9ab20"
ORIGINAL = "69f9c7cae7c9e2d869f985a06f68cb62a1f2531b74f5c69cf537130c794b70da"
QR = "6c465ae07f9dbd8f2ce91d54f4fd0b3b0e57875eecb79e96d7498e2e0762a3df"
TIMER = "vps-control-metrics.timer"
SERVICE = "vps-control-metrics.service"
FILES = ("agent/src/collect_metrics.py", "agent/src/metrics_history.py", "database/metrics_v1.sql",
         "src/app/Capacity.php", "src/app/DisplayTime.php", "src/app/Dashboard.php", "src/resources/dashboard.php", "src/resources/admin.php")
PHP = "/usr/bin/php8.4"
SYSTEMCTL = "/usr/bin/systemctl"


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def run(*args):
    return subprocess.check_output(args, text=True, timeout=40).strip()


def trusted(path):
    info = path.lstat()
    require(path.resolve() == path and info.st_uid == 0 and not info.st_mode & 0o022,
            f"Caminho inseguro: {path}")
    if not stat.S_ISDIR(info.st_mode):
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"Arquivo inesperado: {path}")


def digest(path):
    trusted(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_panel():
    run("/usr/bin/python3", "-I", "-B", APP / "installer/debian/install_panel_dev.py", "verify")


def snapshot():
    files = [Path("/etc/vps-control-panel") / name for name in
             ("nginx.conf", "site.conf", "fpm.conf", "pool.conf")]
    units = run(SYSTEMCTL, "show", "-p", "ActiveState,MainPID,UnitFileState", "nginx.service",
                "php8.4-fpm.service", "ssh.service", "vps-control-panel-fpm.service",
                "vps-control-panel-web.service", "vps-control-audit-prune.timer", "vps-control-agent.socket")
    return units, [digest(p) for p in files if p.is_file()]


def swap(data):
    with tempfile.TemporaryDirectory(dir=ROUTE.parent) as folder:
        tmp = Path(folder) / "auth.php"
        tmp.write_bytes(data)
        tmp.chmod(stat.S_IMODE(ROUTE.stat().st_mode))
        run(PHP, "-n", "-l", tmp)
        os.replace(tmp, ROUTE)


def stop():
    run(SYSTEMCTL, "disable", "--now", TIMER)
    run(SYSTEMCTL, "stop", SERVICE)


def ready():
    deadline = time.monotonic() + 100
    print("Aguardando duas amostras novas, cerca de 65 s.", flush=True)
    start = int(time.time()) - 2
    probe = """require '/opt/vps-control-panel/src/app/Dashboard.php';
    $path='/var/lib/vps-control-metrics/metrics.sqlite3';
    if (!is_file($path)) exit;
    $d=VpsControl\\Dashboard::read($path,'1h',time());
    $db=new PDO('sqlite:'.$path,null,null,[PDO::SQLITE_ATTR_OPEN_FLAGS=>PDO::SQLITE_OPEN_READONLY]);
    $rows=$db->query('SELECT sampled_at FROM samples ORDER BY minute DESC LIMIT 2')->fetchAll(PDO::FETCH_COLUMN);
    if (count($rows)==2 && !$d['stale'] && $d['latest'][0]!==null) echo implode(' ', $rows);
    """
    while time.monotonic() < deadline:
        time.sleep(3)
        run(SYSTEMCTL, "is-active", "--quiet", TIMER)
        require(run(SYSTEMCTL, "show", "-p", "Result", "--value", SERVICE) == "success",
                "Falha no serviço de coleta")
        result = run("/usr/sbin/runuser", "-u", "vps-control-panel", "--", PHP, "-r", probe)
        if result:
            last, first = map(int, result.split())
            if first >= start and 55 <= last - first <= 65:
                print(f"OK leitura pelo PHP sem root, intervalo de {last-first} s.")
                return
    raise RuntimeError("Não foram confirmadas duas amostras consecutivas")


def new_file(path, data, stack):
    with path.open("xb") as target:
        stack.callback(path.unlink)
        target.write(data)
    path.chmod(0o644)


def deploy(action):
    for path in (APP, APP/"src", APP/"src/routes", APP/"src/resources", APP/"src/app",
                 APP/"database", BACKUP.parent, UNITS, APP/"installer", APP/"installer/debian",
                 APP/"installer/debian/install_panel_dev.py"):
        trusted(path)
    library = APP/"src/resources/qrcode.js"
    bundled = (SOURCE/"src/resources/qrcode.js").read_bytes()
    require(hashlib.sha256(bundled).hexdigest() == QR, "Biblioteca QR inválida no pacote")
    missing = not os.path.lexists(library)
    if missing:
        require(action == "install", "Biblioteca QR ausente. Verifique a instalação.")
    else:
        require(digest(library) == QR, "Biblioteca QR local diferente. Arquivo preservado.")
    verify_panel()
    before = snapshot()
    target = (SOURCE/"src/routes/auth.php").read_bytes()
    saved = BACKUP/"auth.php"
    payload = {APP/name: (SOURCE/name).read_bytes() for name in FILES}
    for unit in (SERVICE, TIMER):
        payload[UNITS/unit] = (SOURCE/"installer/templates"/unit).read_bytes()
    if action != "install":
        trusted(APP/"agent")
        trusted(APP/"agent/src")
        trusted(BACKUP)
        require(digest(saved) in (LEGACY, ORIGINAL), "Backup divergente")
        for path, data in payload.items():
            trusted(path)
            require(path.read_bytes() == data, f"Alteração local em {path}")
        if action == "rollback":
            trusted(ROUTE)
            require(ROUTE.read_bytes() == target, "Rota alterada")
            stop()
            swap(saved.read_bytes())
            time.sleep(3)
            verify_panel()
            print("OK painel anterior restaurado, coleta desativada, histórico preservado.")
            return
    expected = digest(ROUTE)
    require(expected in (LEGACY, ORIGINAL), "Rota DEV desconhecida. Arquivo preservado.")
    if action == "reactivate":
        require(expected == digest(saved), "A rota atual diverge do backup.")
    if missing:
        payload[library] = bundled
    original = ROUTE.read_bytes()
    with ExitStack() as undo:
        if action == "install":
            for path in (*payload, BACKUP, STATE, APP/"agent"):
                require(not os.path.lexists(path), f"Destino existente preservado: {path}")
            listing = run(SYSTEMCTL, "list-unit-files", "--no-legend", "--no-pager")
            loaded = run(SYSTEMCTL, "list-units", "--all", "--plain", "--no-legend", "--no-pager")
            existing = {line.split()[0] for line in (listing + "\n" + loaded).splitlines() if line.strip()}
            for unit in (TIMER, SERVICE):
                require(unit not in existing and not os.path.lexists(UNITS / "timers.target.wants" / unit),
                        f"Unidade já existente: {unit}")
            BACKUP.mkdir(mode=0o700)
            undo.callback(BACKUP.rmdir)
            with saved.open("xb") as backup:
                undo.callback(saved.unlink)
                backup.write(original)
            require(digest(saved) == expected, "Falha ao validar o backup")
            print(f"OK backup em {saved}", flush=True)
            undo.callback(run, SYSTEMCTL, "daemon-reload")
            for folder in (APP/"agent", APP/"agent/src"):
                folder.mkdir()
                folder.chmod(0o755)
                undo.callback(folder.rmdir)
            for path, data in payload.items():
                new_file(path, data, undo)
            run("/usr/bin/systemd-analyze", "verify", UNITS/SERVICE, UNITS/TIMER)
            run(SYSTEMCTL, "daemon-reload")
        for name in FILES:
            if name.endswith(".php"):
                run(PHP, "-n", "-l", APP/name)
        for unit in (TIMER, SERVICE):
            require(run(SYSTEMCTL, "show", "-p", "FragmentPath", "--value", unit) == str(UNITS/unit)
                    and not run(SYSTEMCTL, "show", "-p", "DropInPaths", "--value", unit),
                    f"Definição inesperada de {unit}")
        # Keep the verified staging files for a retry, even if startup fails.
        undo.pop_all()
        require(digest(library) == QR, "Falha ao conferir a biblioteca QR")
        print("OK biblioteca QR local e backup verificados.", flush=True)
        undo.callback(stop)
        run(SYSTEMCTL, "enable", "--now", TIMER)
        run(SYSTEMCTL, "is-enabled", "--quiet", TIMER)
        ready()
        require(ROUTE.read_bytes() == original, "Alteração concorrente na rota")
        swap(target)
        undo.callback(swap, original)
        time.sleep(3)
        verify_panel()
        require(before == snapshot(), "Alteração nas configurações ou serviços monitorados")
        undo.pop_all()
    print("RESULTADO: dashboard instalado, timer ativo e habilitado, HTTPS e serviços verificados.")


if __name__ == "__main__":
    require(os.geteuid() == 0 and len(sys.argv) == 2 and sys.argv[1] in ("install", "rollback", "reactivate"),
            "Uso como root: install, rollback ou reactivate")
    os.umask(0o077)
    def interrupt(*_):
        raise SystemExit(1)
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupt)
    import fcntl
    lock = os.open(APP, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        deploy(sys.argv[1])
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"FALHA: {error}")
