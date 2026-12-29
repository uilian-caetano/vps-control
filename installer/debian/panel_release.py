"""Reversible code-only maintenance of a managed panel on Debian 13."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def safe(path, directory):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o022
            and (directory or info.st_nlink == 1), f"origem ou permissões inseguras em {path}")


def digest(path):
    safe(path, False)
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def tree(root):
    safe(root, True)
    result = {}
    for item in sorted(root.iterdir()):
        if item.is_dir():
            result[item.name] = tree(item)
        else:
            result[item.name] = digest(item)
    return result


def stage(source, dest):
    safe(source, True)
    for name in ("src", "database", "vendor"):
        tree(source / name)
        shutil.copytree(source / name, dest / name)
    files = ["BUILD", "VERSION", "installer/debian/install_panel_dev.py",
             "installer/debian/panel_release.py", "agent/src/collect_metrics.py",
             "agent/src/metrics_history.py", "agent/src/local_health.py", "agent/src/python_worker.py",
             "agent/src/component_worker.py", "installer/debian/prepare_host.py",
             "agent/src/site_data_worker.py", "agent/src/hosting_worker.py", "agent/src/server.py", "installer/debian/site_files.py", "installer/debian/site_sqlite.py",
             "installer/debian/site_specs.py", "installer/debian/site_accounts.py", "installer/debian/provision_site_account.py",
             "installer/debian/bind_site_inventory.py", "installer/debian/activate_hosting_site.py",
             "installer/debian/site_dns.py", "installer/debian/site_public_policy.py",
             "installer/debian/site_hosting_plan.py", "installer/debian/site_hosting_guard.py", "installer/debian/site_hosting_transaction.py"]
    for name in files:
        path = source / name
        for parent in path.relative_to(source).parents:
            safe(source / parent, True)
        safe(path, False)
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    for name in ("vendor/autoload.php", "src/public/index.php", "src/app/Capacity.php"):
        safe(dest / name, False)
    build(dest)


def build(path):
    safe(path / "BUILD", False)
    text = (path / "BUILD").read_text().strip()
    require(len(text) == 6 and text.isascii() and text.isdecimal(), "build inválido")
    return int(text)


def record(app, units):
    return {"app": tree(app), "units": {p.name: digest(p) for p in units}}


def publish_manifest(path, state):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
        json.dump(state, temp, sort_keys=True)
        temp.flush()
        os.fsync(temp.fileno())
    os.replace(temp.name, path)


def reinstall(panel, app, units, expected):
    history = app.parent / ".vps-control-releases"
    safe(history, True)
    marker = history / "uninstalled.json"
    safe(marker, False)
    name = json.loads(marker.read_text())["backup"]
    require(Path(name).name == name and name not in ("", ".", ".."), "referência inválida")
    backup = history / name
    safe(backup, True)
    saved = backup / "app"
    sources = [backup / unit.name for unit in units]
    require(record(saved, sources) == expected, "backup divergente")
    require(not any(os.path.lexists(p) for p in [app, *units]), "destinos ocupados")
    require(not panel.listeners(), "porta ocupada")
    restored = []
    saved.rename(app)
    try:
        for unit in units:
            (backup / unit.name).rename(unit)
            restored.append(unit)
        panel.systemctl("daemon-reload")
        panel.activate()
        marker.unlink()
    except BaseException:
        if len(restored) == len(units):
            panel.stop_panel()
        for unit in reversed(restored):
            unit.rename(backup / unit.name)
        app.rename(saved)
        panel.systemctl("daemon-reload")
        raise
    return app


def transition(action, panel):
    app = panel.APP
    manifest = panel.CONFIG / "release.json"
    safe(panel.CONFIG, True)
    safe(manifest, False)
    previous = json.loads(manifest.read_text())
    units = [panel.UNIT_DIR / name for name in panel.UNITS]
    safe(app.parent, True)
    safe(panel.UNIT_DIR, True)
    if action == "reinstall":
        return reinstall(panel, app, units, previous)
    before = record(app, units)
    require(before["units"] == previous["units"], "unidades locais divergentes")
    require(action in ("repair", "update", "uninstall", "rollback"), "operação inválida")
    if action != "repair":
        require(before == previous, "código local divergente")
    history = app.parent / ".vps-control-releases"
    history.mkdir(mode=0o700, exist_ok=True)
    safe(history, True)
    require(history.stat().st_mode & 0o077 == 0, "histórico não privado")
    backup = Path(tempfile.mkdtemp(prefix=str(time.time_ns())+"-", dir=history))
    candidate = backup / "candidate"
    if action == "rollback":
        marker = history / "rollback.json"
        safe(marker, False)
        target = json.loads(marker.read_text())
        name = target["backup"]
        require(name and Path(name).name == name and name not in (".", ".."), "referência inválida")
        prior = history / name
        safe(prior, True)
        safe(prior / "previous.json", False)
        expected = json.loads((prior / "previous.json").read_text())
        require(target["current"] == before, "a versão ativa mudou")
        require(record(prior / "app", units) == expected, "backup divergente")
        require(build(prior / "app") < build(app), "versão anterior indisponível")
        shutil.copytree(prior / "app", candidate)
        require(record(candidate, units) == expected, "cópia divergente")
    elif action != "uninstall":
        candidate.mkdir(mode=0o755)
        stage(panel.SOURCE, candidate)
        if action == "repair":
            require(tree(candidate) == previous["app"], "reparo exige o pacote original")
        else:
            require(build(candidate) > build(app), "atualização exige build superior")
            require(tree(candidate / "database") == tree(app / "database"), "migração exige revisão separada")
    publish_manifest(backup / "previous.json", before)
    saved = backup / "app"
    removed = []
    try:
        panel.stop_panel()
        require(record(app, units) == before, "arquivos mudaram durante a operação")
        app.rename(saved)
        if action == "uninstall":
            for unit in units:
                unit.rename(backup / unit.name)
                removed.append(unit)
            panel.systemctl("daemon-reload")
            require(not panel.listeners(), "listener remanescente")
            publish_manifest(history / "uninstalled.json", {"backup": backup.name})
        else:
            candidate.rename(app)
            panel.activate()
            current = record(app, units)
            if action == "update":
                publish_manifest(history / "rollback.json", {"current": current, "backup": backup.name})
            publish_manifest(manifest, current)
    except BaseException:
        if saved.exists():
            if app.exists():
                panel.stop_panel()
                app.rename(backup / "failed")
            saved.rename(app)
            for unit in removed:
                (backup / unit.name).rename(unit)
            panel.systemctl("daemon-reload")
        if before == previous and record(app, units) == previous:
            panel.activate()
        raise
    return backup


def main():
    import fcntl
    import syslog
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import install_panel_dev as panel
    require(os.geteuid() == 0 and sys.stdin.isatty(), "requer root e terminal")
    os.umask(0o022)
    action, = sys.argv[1:]
    require(action in ("update", "repair", "uninstall", "reinstall", "rollback"), "operação inválida")
    with open("/run/lock/vps-control-panel-dev.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print("Manutenção com interrupção do painel. Código anterior preservado em /opt/.vps-control-releases.")
        print("Dados, configurações, agente e pacotes permanecem. A desinstalação retira o painel e suas unidades.")
        require(input(f"Digite {action} para confirmar: ") == action, "cancelado")
        syslog.openlog("vps-control")
        syslog.syslog("início " + action)
        try:
            panel.select_installed_units()
            backup = transition(action, panel)
        except BaseException:
            syslog.syslog(syslog.LOG_ERR, "falha " + action)
            raise
        syslog.syslog("concluído " + action)
        print("OK", action, "destino", backup)


if __name__ == "__main__":
    main()
