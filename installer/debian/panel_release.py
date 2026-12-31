"""Reversible code-only maintenance of a managed panel on Debian 13."""
import grp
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


def normalize_code_modes(root):
    """Published code is readable by separated service UIDs even under 0077.

    Only verified staged code is normalized, never configs, keys, database
    contents, history or the private parent staging directory. No writes by
    group/other; preserve executable bits only for previously executable files.
    """
    safe(root,True)
    for current,dirs,files in os.walk(root,followlinks=False):
        directory=Path(current);safe(directory,True);directory.chmod(0o755)
        if os.geteuid()==0:os.chown(directory,0,0)
        for name in dirs:safe(directory/name,True)
        for name in files:
            path=directory/name;safe(path,False);mode=path.stat().st_mode
            path.chmod(0o755 if mode&0o111 else 0o644)
            if os.geteuid()==0:os.chown(path,0,0)


def stage(source, dest):
    safe(source, True)
    for name in ("src", "database", "vendor"):
        tree(source / name)
        shutil.copytree(source / name, dest / name)
    files = ["BUILD", "VERSION", "installer/debian/install_panel_dev.py",
             "installer/debian/panel_release.py", "agent/src/collect_metrics.py",
             "agent/src/metrics_history.py", "agent/src/local_health.py", "agent/src/python_worker.py",
             "agent/src/component_worker.py", "installer/debian/prepare_host.py", "installer/debian/preflight.sh", "installer/debian/install_state.sh",
             "agent/src/site_data_worker.py", "agent/src/hosting_worker.py", "agent/src/hosting_dispatch.py", "agent/src/active_backup_dispatch.py", "agent/src/hosting_request_receipt.py", "agent/src/site_backup_worker.py", "agent/src/server.py", "installer/debian/site_files.py", "installer/debian/site_log_scope.py", "installer/debian/site_log_cli.py", "installer/debian/site_log_maintenance.py", "installer/debian/site_python_log_projection.py", "installer/debian/site_log_migration.py", "installer/debian/site_log_migration_runtime.py", "installer/templates/vps-control-site-log-worker.service", "installer/templates/vps-control-site-log-worker.timer", "installer/debian/site_sqlite.py",
             "installer/debian/site_specs.py", "installer/debian/site_python.py", "installer/debian/site_python_publication.py", "installer/debian/site_python_runtime.py", "installer/debian/site_python_qa_smoke.py", "installer/debian/site_python_ready.py", "installer/debian/site_python_http_transaction.py", "installer/debian/site_python_starter.py", "installer/debian/site_python_bundle.py", "installer/debian/site_python_intake.py", "installer/debian/site_python_stage.py", "installer/debian/site_python_code_swap.py", "installer/debian/site_python_deploy_transaction.py", "installer/debian/site_python_candidate_cli.py", "installer/debian/site_python_deploy_runtime.py", "installer/debian/site_python_inline_deploy.py", "installer/debian/site_optional_database_plan.py", "installer/debian/site_server_timezone.py", "installer/debian/site_timezone_maintenance.py", "installer/debian/site_optional_database_inventory.py", "installer/debian/site_redis_lifecycle.py", "installer/debian/site_redis_maintenance.py", "installer/debian/site_redis_qa_smoke.py", "installer/debian/site_redis_ready.py", "installer/debian/site_mariadb_contract.py", "installer/debian/site_mariadb_inventory.py", "installer/debian/site_mariadb_runtime.py", "installer/debian/site_mariadb_deadline.py", "installer/debian/site_mariadb_prepared.py", "installer/debian/site_mariadb_host_transaction.py", "installer/debian/site_mariadb_activation_assets.py", "installer/debian/site_mariadb_vendor.py", "installer/debian/site_mariadb_tenant_maintenance.py", "installer/debian/site_mariadb_host_maintenance.py", "installer/debian/site_optional_database_budget.py", "installer/debian/site_optional_database_host_inventory.py", "installer/debian/site_panel_backup_status.py", "installer/debian/site_backup_manifest.py", "installer/debian/site_backup_writer.py", "installer/debian/site_backup_capture.py", "installer/debian/site_backup_stream_worker.py", "installer/debian/site_backup_child.py", "installer/debian/site_backup_pipeline.py", "installer/debian/site_backup_verify_worker.py", "installer/debian/site_backup_maintenance.py", "installer/debian/site_backup_setup.py", "installer/debian/site_backup_inventory.py", "installer/debian/site_backup_verify_archive.py", "installer/templates/vps-control-site-backup-worker.service", "installer/templates/vps-control-site-backup-worker.timer", "installer/debian/site_backup_cgroup.py", "installer/debian/site_backup_cleanup_worker.py", "installer/debian/site_backup_quiescence.py", "installer/debian/site_backup_transaction.py", "installer/debian/site_backup_keyring.py", "installer/debian/site_backup_restore_stage.py", "installer/debian/site_backup_restore_worker.py", "installer/debian/site_backup_restore_pipeline.py", "installer/debian/site_backup_restore_transaction.py", "installer/debian/site_backup_restore_materialize.py", "installer/debian/site_backup_restore_scope.py", "installer/debian/site_backup_restore_unit.py", "installer/debian/site_backup_restore_request.py", "installer/debian/site_backup_restore_runtime.py", "installer/debian/site_backup_restore_live_worker.py", "installer/debian/site_backup_restore_launcher.py", "installer/debian/site_backup_restore_verify_live.py", "installer/debian/site_backup_restore_retained.py", "installer/debian/site_backup_active_locks.py", "installer/debian/site_backup_active_unit.py", "installer/debian/site_backup_active_maintenance.py", "installer/debian/site_backup_active_boundary.py", "installer/debian/site_backup_active_runtime.py", "installer/debian/site_backup_active_restore_unit.py", "installer/debian/site_backup_active_restore_transaction.py", "installer/debian/site_backup_active_restore_scope.py", "installer/debian/site_backup_active_restore_runtime.py", "installer/debian/site_backup_active_restore_recovery.py", "installer/debian/site_backup_active_restore_worker.py", "installer/debian/site_backup_active_request.py", "installer/debian/site_backup_metadata.py", "installer/debian/site_backup_active_worker.py", "installer/debian/site_backup_active_launcher.py", "installer/debian/site_backup_restore_promote.py", "installer/debian/site_backup_restore_materialize_worker.py", "installer/debian/site_backup_restore_materialization.py", "installer/debian/site_firewall_plan.py", "installer/debian/site_firewall_inventory.py", "installer/debian/site_firewall_status.py", "installer/debian/site_firewall_protection.py", "installer/templates/vps-control-firewall-status.service", "installer/templates/vps-control-firewall-status.timer", "installer/debian/site_firewall_transaction.py", "installer/debian/site_firewall_ownership.py", "installer/debian/site_firewall_runtime.py", "installer/debian/activate_python_http.py", "installer/debian/activate_python_tls.py", "installer/debian/python_dependency_plan.py", "installer/debian/site_dependency_maintenance.py", "installer/debian/component_review.py", "installer/debian/prepare_python_site.py", "installer/debian/deploy_python.py", "installer/debian/site_accounts.py", "installer/debian/provision_site_account.py",
             "installer/debian/bind_site_inventory.py", "installer/debian/activate_hosting_site.py", "installer/debian/hosting_runtime.py",
             "installer/templates/vps-control-hosting-worker.service", "installer/templates/vps-control-hosting-worker.timer",
             "installer/templates/vps-control-site-data-worker.service",
             "installer/debian/site_dns.py", "installer/debian/site_public_policy.py",
             "installer/debian/site_publication_plan.py", "installer/debian/site_runtime_schema.py", "installer/debian/site_runtime_maintenance.py", "installer/debian/site_publication_journal.py", "installer/debian/site_publication_inventory.py", "installer/debian/site_publication_runner.py", "installer/debian/site_removal_quarantine.py", "installer/debian/site_removal.py", "installer/debian/site_python_removal.py", "installer/debian/site_removal_public.py", "installer/debian/site_removal_renewal.py", "installer/debian/site_removal_dns.py", "installer/debian/github_qa_policy.py", "installer/debian/github_qa_client.py", "installer/debian/github_qa_credential.py", "installer/debian/github_qa_deploy.py", "installer/debian/install_github_qa_updater.py", "installer/debian/site_sftp_plan.py", "installer/debian/site_sftp_login_names.py", "installer/debian/site_sftp_identity_projection.py", "installer/debian/site_sftp_alias_assets.py", "installer/debian/site_sftp_private_namespace.py", "installer/debian/site_sftp_alias_startup.py", "installer/debian/site_sftp_alias_store.py", "installer/debian/site_sftp_alias_lock_proof.py", "installer/debian/site_sftp_alias_unit.py", "installer/debian/site_sftp_alias_runtime.py", "installer/debian/site_sftp_alias_daemon.py", "installer/debian/site_sftp_external_plan.py", "installer/debian/site_sftp_external_guard_probe.py", "installer/debian/site_sftp_external_projection.py", "installer/debian/site_sftp_external_transaction.py", "installer/debian/site_sftp_external_lease.py", "installer/debian/site_sftp_external_marker_io.py", "installer/debian/site_sftp_external_startup.py", "installer/debian/site_sftp_external_boundary.py", "installer/debian/site_sftp_external_daemon.py", "installer/debian/site_sftp_external_receipt.py", "installer/debian/site_sftp_external_runtime.py", "installer/debian/site_sftp_external_block.py", "installer/debian/site_sftp_external_recovery.py", "installer/debian/site_sftp_external_cli.py", "installer/debian/site_sftp_private_scope.py", "installer/debian/site_sftp_private_frames.py", "installer/debian/site_sftp_private_projection.py", "installer/debian/site_sftp_private_child.py", "installer/debian/site_sftp_private_runtime.py", "installer/debian/site_sftp_alias_receipt.py", "installer/debian/site_sftp_alias_coordinator.py", "installer/debian/site_sftp_auth_policy.py", "installer/debian/site_sftp_mixed_inventory.py", "installer/debian/site_sftp_password_ingress.py", "installer/debian/site_sftp_password_store.py", "installer/debian/site_sftp_mixed_store.py", "installer/debian/site_sftp_mixed_files.py", "installer/debian/site_sftp_password_pam.py", "installer/debian/site_sftp_mixed_sshd.py", "installer/debian/site_sftp_mixed_lifecycle.py", "installer/debian/site_sftp_password_ready.py", "installer/debian/site_sftp_password_qa_smoke.py", "installer/debian/site_sftp_password_maintenance.py", "installer/debian/release_compatibility.py", "installer/debian/site_sftp_mount.py", "installer/debian/site_sftp_registry.py", "installer/debian/site_sftp_store.py", "installer/debian/site_sftp_identity.py", "installer/debian/site_sftp_files.py", "installer/debian/site_sftp_sshd.py", "installer/debian/site_sftp_systemd.py", "installer/debian/site_sftp_lifecycle.py", "installer/debian/site_sftp_qa_smoke.py", "installer/debian/install_sftp_worker.py", "installer/templates/vps-control-sftp-worker.service", "installer/templates/vps-control-sftp-worker.timer", "installer/debian/github_qa_auto.py", "installer/debian/github_qa_schedule.py", "installer/debian/github_qa_schedule_config.py", "installer/debian/github_qa_auto_runtime.py", "installer/templates/50-vps-control-auto.conf", "agent/src/github_qa_worker.py", "agent/src/sftp_worker.py", "installer/templates/vps-control-qa-updater.service", "installer/templates/vps-control-qa-updater.timer", "installer/debian/site_hosting_plan.py", "installer/debian/site_hosting_guard.py", "installer/debian/site_hosting_transaction.py", "installer/debian/site_cloudflare.py", "installer/debian/site_cloudflare_zone_policy.py", "installer/debian/site_cloudflare_registry.py", "installer/debian/site_dns_ownership.py", "installer/debian/site_cloudflare_admin.py", "installer/debian/cloudflare_ingress.py", "installer/debian/panel_public_proxy.py", "installer/debian/panel_public_plan.py", "installer/debian/panel_public_transaction.py", "installer/debian/panel_public_admin.py", "installer/debian/panel_public_renew_hook.py", "installer/debian/site_acme_plan.py", "installer/debian/site_acme_certificate.py", "installer/debian/site_hosting_tls_plan.py", "installer/debian/site_hosting_tls_transaction.py", "installer/debian/activate_hosting_tls.py", "installer/debian/site_tls_renew_hook.py", "installer/debian/site_tls_status.py"]
    for name in files:
        path = source / name
        for parent in path.relative_to(source).parents:
            safe(source / parent, True)
        safe(path, False)
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    normalize_code_modes(dest)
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
    if set(panel.FIREWALL_STATUS_UNITS)&{unit.name for unit in units}:compatible_firewall_status_state()
    if set(panel.SITE_BACKUP_UNITS)&{unit.name for unit in units}:compatible_backup_stage()
    restored = []
    saved.rename(app)
    try:
        for unit in units:
            restore_unit(backup / unit.name, unit, expected["units"][unit.name])
            restored.append(unit)
        panel.systemctl("daemon-reload")
        panel.activate()
        marker.unlink()
    except BaseException:
        if len(restored) == len(units):
            panel.stop_panel()
        for unit in reversed(restored):
            remove_unit(unit, expected["units"][unit.name])
        app.rename(saved)
        panel.systemctl("daemon-reload")
        raise
    return app


SITE_BACKUP_STAGE=Path("/run/vps-control-site-backup")

def compatible_backup_stage():
    path=SITE_BACKUP_STAGE
    if not os.path.lexists(path):return
    info=path.lstat()
    require(path.resolve()==path and stat.S_ISDIR(info.st_mode) and info.st_uid==0
            and not info.st_mode&0o022 and not any(path.iterdir()),"staging de backup pré-existente exige revisão")
    require(not any(line.split()[4]==str(path) or line.split()[4].startswith(str(path)+"/")
                    for line in Path("/proc/self/mountinfo").read_text().splitlines()),"mount de backup externo exige revisão")

FIREWALL_STATUS_STATE=Path("/var/lib/vps-control-firewall-status")


def compatible_firewall_status_state():
    # A rollback/uninstall can preserve a known status projection. Permit
    # reactivation only if it is the exact harmless projection with correct
    # directory ownership. Never let systemd reown unknown content.
    path=FIREWALL_STATUS_STATE
    if not os.path.lexists(path):return
    info=path.lstat()
    require(path.resolve()==path and stat.S_ISDIR(info.st_mode) and info.st_uid==0
            and stat.S_IMODE(info.st_mode)==0o750,"estado firewall pré-existente exige revisão")
    try:gid=grp.getgrnam("vps-control-agent").gr_gid
    except KeyError:raise RuntimeError("grupo de firewall ausente") from None
    require(info.st_gid==gid,"grupo de estado firewall divergente")
    entries=list(path.iterdir())
    require(len(entries)<=1 and all(p.name=="status.json" for p in entries),"estado firewall pré-existente exige revisão")
    if entries:
        fd=os.open(entries[0],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        try:
            f=os.fstat(fd)
            require(stat.S_ISREG(f.st_mode) and f.st_uid==0 and f.st_gid==gid and f.st_nlink==1
                    and stat.S_IMODE(f.st_mode)==0o640 and 0<f.st_size<=256,"projeção anterior firewall divergente")
            value=json.loads(os.read(fd,257))
            require(type(value) is dict and set(value)=={"status","checked_at"} and
                    value["status"] in ("not-configured","review","unavailable") and type(value["checked_at"]) is int
                    and value["checked_at"]>0,"projeção anterior firewall divergente")
        finally:os.close(fd)

UID_WORKERS = ("vps-control-hosting-worker.service", "vps-control-site-data-worker.service")
UID_CAP = b"AmbientCapabilities=CAP_SETUID\n"


def uid_worker_change(before, after):
    # Only the narrowly reviewed capability repair may change an existing unit.
    return UID_CAP not in before and after == before.rstrip(b"\n") + b"\n" + UID_CAP


HOSTING_RW = b"ReadWritePaths=/etc /srv /var/lib/vps-control-panel /var/lib/vps-control-agent-jobs /var/lib/vps-control-sites /var/lib/vps-control-hosting /run/lock -/run/php\n"
TLS_RW = HOSTING_RW.rstrip(b"\n") + b" /var/lib/vps-control-acme -/var/lib/letsencrypt -/var/log/letsencrypt\n"


SYNTAX_RW = TLS_RW.rstrip(b"\n") + b" -/var/log/php8.4-fpm.log -/run/nginx.pid -/var/log/nginx/access.log -/var/log/nginx/error.log\n"
HOSTING_CAP = b"CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH CAP_FOWNER CAP_SETUID CAP_SETGID CAP_AUDIT_WRITE\n"
SYNTAX_CAP = HOSTING_CAP.rstrip(b"\n") + b" CAP_NET_BIND_SERVICE\n"


def managed_worker_change(name, before, after):
    if uid_worker_change(before, after):
        return True
    if name != "vps-control-hosting-worker.service":
        return False
    # Active-site backup uses a bounded 360s parent window. Accept only
    # that exact timeout migration for the already-managed hosting worker.
    old_timeout=b"TimeoutStartSec=210\n";new_timeout=b"TimeoutStartSec=360\n"
    if before.count(old_timeout)==1 and before.replace(old_timeout,new_timeout,1)==after:
        return True
    candidate = before
    if before.count(HOSTING_RW) == 1:
        candidate = before.replace(HOSTING_RW, TLS_RW, 1)
        if candidate == after or uid_worker_change(candidate, after):
            return True
    if candidate.count(TLS_RW) != 1 or candidate.count(HOSTING_CAP) != 1:
        return False
    candidate = candidate.replace(TLS_RW, SYNTAX_RW, 1).replace(HOSTING_CAP, SYNTAX_CAP, 1)
    return candidate == after or uid_worker_change(candidate, after)


def configure_units(panel, names):
    panel.UNITS = tuple(names)
    panel.MONITOR_SERVICES = tuple(name+".service" for name in panel.MONITORS if name+".service" in names)
    panel.MONITOR_TIMERS = tuple(name+".timer" for name in panel.MONITORS if name+".timer" in names)


def sync_unit_directory(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)


def unit_signature(info):
    return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def unit_snapshot(source):
    safe(source,False)
    info=source.lstat()
    require(0<info.st_size<=1024*1024,"tamanho de unidade inválido")
    fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as stream:
        live=os.fstat(stream.fileno())
        require(unit_signature(live)==unit_signature(info),"unidade mudou antes da leitura")
        body=stream.read(1024*1024+1)
        require(unit_signature(os.fstat(stream.fileno()))==unit_signature(info),"unidade mudou durante leitura")
    require(len(body)==info.st_size and unit_signature(source.lstat())==unit_signature(info),"unidade mudou durante leitura")
    return body,info


def create_unit(source, dest, *, expected=None):
    """Exclusive durable copy, also valid across systemd private bind mounts."""
    body,info=unit_snapshot(source)
    checksum=hashlib.sha256(body).hexdigest()
    require(expected is None or checksum==expected,"origem de unidade divergente")
    safe(dest.parent,True)
    with tempfile.NamedTemporaryFile(dir=dest.parent,prefix=".hosting-unit-",delete=False) as output:
        temporary=Path(output.name)
        try:
            if os.geteuid()==0:os.fchown(output.fileno(),info.st_uid,info.st_gid)
            os.fchmod(output.fileno(),stat.S_IMODE(info.st_mode))
            output.write(body);output.flush();os.fsync(output.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True);raise
    created=temporary.lstat()
    linked=False
    try:
        os.link(temporary,dest,follow_symlinks=False);linked=True
        temporary.unlink()
        sync_unit_directory(dest.parent)
        require(digest(dest)==checksum,"cópia de unidade divergente")
    except BaseException:
        if linked:
            current=dest.lstat()
            require((current.st_dev,current.st_ino)==(created.st_dev,created.st_ino),
                    "unidade criada foi substituída")
            dest.unlink();sync_unit_directory(dest.parent)
        raise
    finally:
        temporary.unlink(missing_ok=True)


def remove_unit(unit, expected):
    body,info=unit_snapshot(unit)
    require(hashlib.sha256(body).hexdigest()==expected and unit_signature(unit.lstat())==unit_signature(info),
            "unidade alterada; revisão necessária")
    unit.unlink();sync_unit_directory(unit.parent)


def archive_unit(unit, backup, expected, removed):
    # /opt and /etc/systemd/system are distinct mount points in the real
    # ProtectSystem=strict updater even when their devices match. rename
    # is not a valid transfer. Preserve a verified durable copy first.
    dest=backup/unit.name
    create_unit(unit,dest,expected=expected)
    removed.append(unit)
    remove_unit(unit,expected)


def restore_unit(backup, unit, expected):
    require(digest(backup)==expected,"backup de unidade divergente")
    if os.path.lexists(unit):
        prior=backup.lstat();current=unit.lstat()
        require(digest(unit)==expected and (prior.st_mode,prior.st_uid,prior.st_gid)==(current.st_mode,current.st_uid,current.st_gid),
                "destino de recuperação ocupado")
        return
    create_unit(backup,unit,expected=expected)



def private_sftp_live(*,root=Path("/srv/vps-control/sftp")):
    # Generated copies are not compatible with older revocation code.
    # Metadata only; do not read or delete site data at release time.
    if not os.path.lexists(root):return False
    safe(root,True)
    stage=root/".private-staging"
    if os.path.lexists(stage):
        safe(stage,True)
        if any(stage.iterdir()):return True
    return any(os.path.lexists(p/"private") for p in root.iterdir()
               if p.name.startswith("vps-site-"))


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
        require(not private_sftp_live(),"retire as cópias privadas SFTP antes da reinstalação")
        return reinstall(panel, app, units, previous)
    before = record(app, units)
    require(before["units"] == previous["units"], "unidades locais divergentes")
    require(action in ("repair", "update", "uninstall", "rollback"), "operação inválida")
    if action=="uninstall":require(not private_sftp_live(),"retire as cópias privadas SFTP antes da desinstalação")
    if action != "repair":
        require(before == previous, "código local divergente")
    history = app.parent / ".vps-control-releases"
    history.mkdir(mode=0o700, exist_ok=True)
    safe(history, True)
    require(history.stat().st_mode & 0o077 == 0, "histórico não privado")
    backup = Path(tempfile.mkdtemp(prefix=str(time.time_ns())+"-", dir=history))
    candidate = backup / "candidate"
    original_names = tuple(panel.UNITS)
    next_names = original_names
    hosting = tuple(panel.HOSTING_UNITS)
    firewall = tuple(panel.FIREWALL_STATUS_UNITS)
    backup_units=tuple(panel.SITE_BACKUP_UNITS)
    log_units=tuple(panel.SITE_LOG_UNITS)
    optional_pairs=(hosting,firewall,backup_units,log_units)
    allowed_pairs=tuple(set().union(*(set(pair) for i,pair in enumerate(optional_pairs) if mask&(1<<i))) for mask in range(1<<len(optional_pairs)))
    to_add, to_remove, to_replace = [], [], []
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
        prior_names = set(expected["units"])
        removed_names = set(original_names) - prior_names
        require(prior_names <= set(original_names) and removed_names in allowed_pairs,
                "conjunto anterior de unidades divergente")
        next_names = tuple(name for name in original_names if name in prior_names)
        prior_units = []
        for name in next_names:
            unit = panel.UNIT_DIR / name
            if before["units"][name] != expected["units"][name]:
                require(name in UID_WORKERS, "unidade anterior divergente")
                source = prior / name
                require(digest(source) == expected["units"][name] and
                        managed_worker_change(name, source.read_bytes(), unit.read_bytes()),
                        "backup de unidade incompatível")
                to_replace.append((unit, source))
                prior_units.append(source)
            else:
                prior_units.append(unit)
        to_remove = [unit for unit in units if unit.name in removed_names]
        require(record(prior / "app", prior_units) == expected, "backup divergente")
        require(build(prior / "app") < build(app), "versão anterior indisponível")
        require(build(prior / "app")>=317 or not private_sftp_live(),
                "retire as cópias privadas SFTP antes do rollback para release anterior")
        shutil.copytree(prior / "app", candidate)
        require(record(candidate, prior_units) == expected, "cópia divergente")
    elif action != "uninstall":
        candidate.mkdir(mode=0o755)
        stage(panel.SOURCE, candidate)
        if action == "repair":
            require(tree(candidate) == previous["app"], "reparo exige o pacote original")
        else:
            require(build(candidate) > build(app), "atualização exige build superior")
            require(tree(candidate / "database") == tree(app / "database"), "migração exige revisão separada")
            missing = set().union(*map(set,optional_pairs)) - set(original_names)
            require(missing in allowed_pairs, "par de serviço/timer incompleto")
            if set(firewall)&missing:
                compatible_firewall_status_state()
            if set(backup_units)&missing:compatible_backup_stage()
            if missing:
                to_add = [panel.UNIT_DIR / name for name in (*hosting,*firewall,*backup_units,*log_units) if name in missing]
                for unit in to_add:
                    require(not os.path.lexists(unit), "unidade de hospedagem existente")
                    fragment = panel.systemctl("show", "-p", "LoadState", "--value", unit.name,
                                               capture_output=True, text=True)
                    require(fragment.stdout.strip() == "not-found", "unidade externa ou carregada")
                templates = [candidate / "installer/templates" / unit.name for unit in to_add]
                panel.run("/usr/bin/systemd-analyze", "verify", *templates)
                next_names = original_names + tuple(name for name in (*hosting,*firewall,*backup_units,*log_units) if name in missing)
            for name in UID_WORKERS:
                if name not in original_names:
                    continue
                unit = panel.UNIT_DIR / name
                source = candidate / "installer/templates" / name
                if digest(source) == digest(unit):
                    continue
                require(managed_worker_change(name, unit.read_bytes(), source.read_bytes()),
                        "alteração de unidade não autorizada")
                panel.run("/usr/bin/systemd-analyze", "verify", source)
                to_replace.append((unit, source))
    if action!="uninstall" and set(firewall)&set(next_names):compatible_firewall_status_state()
    if action!="uninstall" and set(backup_units)&set(next_names):compatible_backup_stage()
    publish_manifest(backup / "previous.json", before)
    saved = backup / "app"
    removed, added = [], []
    activation_attempted = False
    step="stop-panel"
    try:
        panel.stop_panel()
        require(record(app, units) == before, "arquivos mudaram durante a operação")
        if action!="uninstall" and set(firewall)&set(next_names):
            compatible_firewall_status_state()
        if action!="uninstall" and set(backup_units)&set(next_names):compatible_backup_stage()
        step="swap-app"
        app.rename(saved)
        if action == "uninstall":
            for unit in units:
                step="archive-unit"
                archive_unit(unit,backup,before["units"][unit.name],removed)
            panel.systemctl("daemon-reload")
            require(not panel.listeners(), "listener remanescente")
            publish_manifest(history / "uninstalled.json", {"backup": backup.name})
        else:
            candidate.rename(app)
            for unit in to_remove:
                step="archive-unit"
                archive_unit(unit,backup,before["units"][unit.name],removed)
            for unit in to_add:
                source = app / "installer/templates" / unit.name
                step="create-unit"
                create_unit(source, unit)
                added.append((unit, digest(source)))
            for unit, source in to_replace:
                if action == "update":
                    source = app / "installer/templates" / unit.name
                step="archive-unit"
                archive_unit(unit,backup,before["units"][unit.name],removed)
                step="create-unit"
                create_unit(source, unit)
                added.append((unit, digest(source)))
            if to_add or to_remove or to_replace:
                step="reload-units"
                configure_units(panel, next_names)
                panel.systemctl("daemon-reload")
            activation_attempted = True
            step="activate-panel"
            panel.activate()
            step="record-release"
            current = record(app, [panel.UNIT_DIR / name for name in next_names])
            if action == "update":
                publish_manifest(history / "rollback.json", {"current": current, "backup": backup.name})
            publish_manifest(manifest, current)
    except BaseException as exc:
        print("QA release rollback:",step,type(exc).__name__,getattr(exc,"errno",None),flush=True)
        if saved.exists():
            if app.exists():
                if activation_attempted:
                    panel.stop_panel()
                for unit, checksum in reversed(added):
                    require(digest(unit) == checksum, "unidade nova alterada; revisão necessária")
                    remove_unit(unit,checksum)
                app.rename(backup / "failed")
            saved.rename(app)
            for unit in removed:
                restore_unit(backup/unit.name,unit,before["units"][unit.name])
            if next_names != original_names:
                configure_units(panel, original_names)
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
