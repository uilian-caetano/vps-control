import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
import panel_release as release


class SyntaxSandboxPolicy(unittest.TestCase):
    def test_narrow_hosting_update(self):
        name = "vps-control-hosting-worker.service"
        old = release.TLS_RW + release.HOSTING_CAP + release.UID_CAP
        new = release.SYNTAX_RW + release.SYNTAX_CAP + release.UID_CAP
        self.assertTrue(release.managed_worker_change(name, old, new))
        self.assertTrue(release.managed_worker_change(name, release.HOSTING_RW + release.HOSTING_CAP, new))
        self.assertFalse(release.managed_worker_change(name, old, new.replace(b"CAP_NET_BIND_SERVICE", b"CAP_SYS_ADMIN")))
        self.assertFalse(release.managed_worker_change(name, old, new + b"ReadWritePaths=/var/log\n"))
        self.assertFalse(release.managed_worker_change("vps-control-site-data-worker.service", old, new))
        template = Path(__file__).resolve().parents[2] / "installer/templates" / name
        self.assertIn(release.SYNTAX_RW, template.read_bytes())
        self.assertIn(release.SYNTAX_CAP, template.read_bytes())


@unittest.skipUnless(os.name == "posix", "permissões Debian")
class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.p = p = Mock(APP=root/"panel", CONFIG=root/"etc", UNIT_DIR=root/"units",
                          UNITS=("panel.service",), HOSTING_UNITS=(), FIREWALL_STATUS_UNITS=(), SITE_BACKUP_UNITS=(), SITE_LOG_UNITS=(), SOURCE=root/"src")
        p.listeners.return_value = []
        for path in (p.APP, p.CONFIG, p.UNIT_DIR, p.SOURCE):
            path.mkdir()
        self.unit = p.UNIT_DIR / p.UNITS[0]
        self.unit.write_text("unit")
        for name in ("src/public/index.php", "src/app/Capacity.php", "database/schema.sql",
                     "vendor/autoload.php", "installer/debian/install_panel_dev.py",
                     "installer/debian/panel_release.py", "agent/src/collect_metrics.py",
                     "agent/src/metrics_history.py", "agent/src/local_health.py", "agent/src/python_worker.py",
                     "agent/src/component_worker.py", "installer/debian/prepare_host.py", "installer/debian/preflight.sh", "installer/debian/install_state.sh",
                     "agent/src/site_data_worker.py", "agent/src/hosting_worker.py", "agent/src/hosting_dispatch.py", "agent/src/active_backup_dispatch.py", "agent/src/hosting_request_receipt.py", "agent/src/site_backup_worker.py", "agent/src/server.py", "installer/debian/site_files.py", "installer/debian/site_log_scope.py", "installer/debian/site_log_cli.py", "installer/debian/site_log_maintenance.py", "installer/debian/site_python_log_projection.py", "installer/debian/site_log_migration.py", "installer/debian/site_log_migration_runtime.py", "installer/templates/vps-control-site-log-worker.service", "installer/templates/vps-control-site-log-worker.timer", "installer/debian/site_sqlite.py",
             "installer/templates/vps-control-hosting-worker.service", "installer/templates/vps-control-hosting-worker.timer",
             "installer/templates/vps-control-site-data-worker.service",
             "installer/debian/site_specs.py", "installer/debian/site_python.py", "installer/debian/site_python_publication.py", "installer/debian/site_python_runtime.py", "installer/debian/site_python_qa_smoke.py", "installer/debian/site_python_ready.py", "installer/debian/site_python_http_transaction.py", "installer/debian/site_python_starter.py", "installer/debian/site_python_bundle.py", "installer/debian/site_python_intake.py", "installer/debian/site_python_stage.py", "installer/debian/site_python_code_swap.py", "installer/debian/site_python_deploy_transaction.py", "installer/debian/site_python_candidate_cli.py", "installer/debian/site_python_deploy_runtime.py", "installer/debian/site_python_inline_deploy.py", "installer/debian/site_optional_database_plan.py", "installer/debian/site_server_timezone.py", "installer/debian/site_timezone_maintenance.py", "installer/debian/site_optional_database_inventory.py", "installer/debian/site_redis_lifecycle.py", "installer/debian/site_redis_maintenance.py", "installer/debian/site_redis_qa_smoke.py", "installer/debian/site_redis_ready.py", "installer/debian/site_mariadb_contract.py", "installer/debian/site_mariadb_inventory.py", "installer/debian/site_mariadb_runtime.py", "installer/debian/site_mariadb_deadline.py", "installer/debian/site_mariadb_prepared.py", "installer/debian/site_mariadb_host_transaction.py", "installer/debian/site_mariadb_activation_assets.py", "installer/debian/site_mariadb_vendor.py", "installer/debian/site_mariadb_tenant_maintenance.py", "installer/debian/site_mariadb_host_maintenance.py", "installer/debian/site_optional_database_budget.py", "installer/debian/site_optional_database_host_inventory.py", "installer/debian/site_panel_backup_status.py", "installer/debian/site_backup_manifest.py", "installer/debian/site_backup_writer.py", "installer/debian/site_backup_capture.py", "installer/debian/site_backup_stream_worker.py", "installer/debian/site_backup_child.py", "installer/debian/site_backup_pipeline.py", "installer/debian/site_backup_verify_worker.py", "installer/debian/site_backup_maintenance.py", "installer/debian/site_backup_setup.py", "installer/debian/site_backup_inventory.py", "installer/debian/site_backup_verify_archive.py", "installer/templates/vps-control-site-backup-worker.service", "installer/templates/vps-control-site-backup-worker.timer", "installer/debian/site_backup_cgroup.py", "installer/debian/site_backup_cleanup_worker.py", "installer/debian/site_backup_quiescence.py", "installer/debian/site_backup_transaction.py", "installer/debian/site_backup_keyring.py", "installer/debian/site_backup_restore_stage.py", "installer/debian/site_backup_restore_worker.py", "installer/debian/site_backup_restore_pipeline.py", "installer/debian/site_backup_restore_transaction.py", "installer/debian/site_backup_restore_materialize.py", "installer/debian/site_backup_restore_scope.py", "installer/debian/site_backup_restore_unit.py", "installer/debian/site_backup_restore_request.py", "installer/debian/site_backup_restore_runtime.py", "installer/debian/site_backup_restore_live_worker.py", "installer/debian/site_backup_restore_launcher.py", "installer/debian/site_backup_restore_verify_live.py", "installer/debian/site_backup_restore_retained.py", "installer/debian/site_backup_active_locks.py", "installer/debian/site_backup_active_unit.py", "installer/debian/site_backup_active_maintenance.py", "installer/debian/site_backup_active_boundary.py", "installer/debian/site_backup_active_runtime.py", "installer/debian/site_backup_active_restore_unit.py", "installer/debian/site_backup_active_restore_transaction.py", "installer/debian/site_backup_active_restore_scope.py", "installer/debian/site_backup_active_restore_runtime.py", "installer/debian/site_backup_active_restore_recovery.py", "installer/debian/site_backup_active_restore_worker.py", "installer/debian/site_backup_active_request.py", "installer/debian/site_backup_metadata.py", "installer/debian/site_backup_active_worker.py", "installer/debian/site_backup_active_launcher.py", "installer/debian/site_backup_restore_promote.py", "installer/debian/site_backup_restore_materialize_worker.py", "installer/debian/site_backup_restore_materialization.py", "installer/debian/site_firewall_plan.py", "installer/debian/site_firewall_inventory.py", "installer/debian/site_firewall_status.py", "installer/debian/site_firewall_protection.py", "installer/templates/vps-control-firewall-status.service", "installer/templates/vps-control-firewall-status.timer", "installer/debian/site_firewall_transaction.py", "installer/debian/site_firewall_ownership.py", "installer/debian/site_firewall_runtime.py", "installer/debian/activate_python_http.py", "installer/debian/activate_python_tls.py", "installer/debian/python_dependency_plan.py", "installer/debian/site_dependency_maintenance.py", "installer/debian/component_review.py", "installer/debian/prepare_python_site.py", "installer/debian/deploy_python.py", "installer/debian/site_accounts.py", "installer/debian/provision_site_account.py",
             "installer/debian/bind_site_inventory.py", "installer/debian/activate_hosting_site.py", "installer/debian/hosting_runtime.py",
             "installer/debian/site_dns.py", "installer/debian/site_public_policy.py",
             "installer/debian/site_publication_plan.py", "installer/debian/site_runtime_schema.py", "installer/debian/site_runtime_maintenance.py", "installer/debian/site_publication_journal.py", "installer/debian/site_publication_inventory.py", "installer/debian/site_publication_runner.py", "installer/debian/site_removal_quarantine.py", "installer/debian/site_removal.py", "installer/debian/site_python_removal.py", "installer/debian/site_removal_public.py", "installer/debian/site_removal_renewal.py", "installer/debian/site_removal_dns.py", "installer/debian/github_qa_policy.py", "installer/debian/github_qa_client.py", "installer/debian/github_qa_credential.py", "installer/debian/github_qa_deploy.py", "installer/debian/install_github_qa_updater.py", "installer/debian/site_sftp_plan.py", "installer/debian/site_sftp_login_names.py", "installer/debian/site_sftp_identity_projection.py", "installer/debian/site_sftp_alias_assets.py", "installer/debian/site_sftp_private_namespace.py", "installer/debian/site_sftp_alias_startup.py", "installer/debian/site_sftp_alias_store.py", "installer/debian/site_sftp_alias_lock_proof.py", "installer/debian/site_sftp_alias_unit.py", "installer/debian/site_sftp_alias_runtime.py", "installer/debian/site_sftp_alias_daemon.py", "installer/debian/site_sftp_external_plan.py", "installer/debian/site_sftp_external_guard_probe.py", "installer/debian/site_sftp_external_projection.py", "installer/debian/site_sftp_external_transaction.py", "installer/debian/site_sftp_external_lease.py", "installer/debian/site_sftp_external_marker_io.py", "installer/debian/site_sftp_external_startup.py", "installer/debian/site_sftp_external_boundary.py", "installer/debian/site_sftp_external_daemon.py", "installer/debian/site_sftp_external_receipt.py", "installer/debian/site_sftp_external_runtime.py", "installer/debian/site_sftp_external_block.py", "installer/debian/site_sftp_external_recovery.py", "installer/debian/site_sftp_external_cli.py", "installer/debian/site_sftp_private_scope.py", "installer/debian/site_sftp_private_frames.py", "installer/debian/site_sftp_private_projection.py", "installer/debian/site_sftp_private_child.py", "installer/debian/site_sftp_private_runtime.py", "installer/debian/site_sftp_alias_receipt.py", "installer/debian/site_sftp_alias_coordinator.py", "installer/debian/site_sftp_auth_policy.py", "installer/debian/site_sftp_mixed_inventory.py", "installer/debian/site_sftp_password_ingress.py", "installer/debian/site_sftp_password_store.py", "installer/debian/site_sftp_mixed_store.py", "installer/debian/site_sftp_mixed_files.py", "installer/debian/site_sftp_password_pam.py", "installer/debian/site_sftp_mixed_sshd.py", "installer/debian/site_sftp_mixed_lifecycle.py", "installer/debian/site_sftp_password_ready.py", "installer/debian/site_sftp_password_qa_smoke.py", "installer/debian/site_sftp_password_maintenance.py", "installer/debian/release_compatibility.py", "installer/debian/site_sftp_mount.py", "installer/debian/site_sftp_registry.py", "installer/debian/site_sftp_store.py", "installer/debian/site_sftp_identity.py", "installer/debian/site_sftp_files.py", "installer/debian/site_sftp_sshd.py", "installer/debian/site_sftp_systemd.py", "installer/debian/site_sftp_lifecycle.py", "installer/debian/site_sftp_qa_smoke.py", "installer/debian/install_sftp_worker.py", "installer/templates/vps-control-sftp-worker.service", "installer/templates/vps-control-sftp-worker.timer", "installer/debian/github_qa_auto.py", "installer/debian/github_qa_schedule.py", "installer/debian/github_qa_schedule_config.py", "installer/debian/github_qa_auto_runtime.py", "installer/templates/50-vps-control-auto.conf", "agent/src/github_qa_worker.py", "agent/src/sftp_worker.py", "installer/templates/vps-control-qa-updater.service", "installer/templates/vps-control-qa-updater.timer", "installer/debian/site_hosting_plan.py", "installer/debian/site_hosting_guard.py", "installer/debian/site_hosting_transaction.py", "installer/debian/site_cloudflare.py", "installer/debian/site_cloudflare_zone_policy.py", "installer/debian/site_cloudflare_registry.py", "installer/debian/site_dns_ownership.py", "installer/debian/site_cloudflare_admin.py", "installer/debian/cloudflare_ingress.py", "installer/debian/panel_public_proxy.py", "installer/debian/panel_public_plan.py", "installer/debian/panel_public_transaction.py", "installer/debian/panel_public_admin.py", "installer/debian/panel_public_renew_hook.py", "installer/debian/site_acme_plan.py", "installer/debian/site_acme_certificate.py", "installer/debian/site_hosting_tls_plan.py", "installer/debian/site_hosting_tls_transaction.py", "installer/debian/activate_hosting_tls.py", "installer/debian/site_tls_renew_hook.py", "installer/debian/site_tls_status.py", "BUILD", "VERSION"):
            target = p.SOURCE / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("000051")
        release.stage(p.SOURCE, p.APP)
        self.manifest = p.CONFIG / "release.json"
        release.publish_manifest(self.manifest, release.record(p.APP, [self.unit]))

    @unittest.skipUnless(getattr(os, "geteuid", lambda: 1)() == 0, "container Debian")
    def test_legacy_manifest(self):
        import install_panel_dev as panel
        with unittest.mock.patch.multiple(panel, CONFIG=self.p.CONFIG, UNIT_DIR=self.p.UNIT_DIR,
                                          UNITS=panel.UNITS, MONITOR_SERVICES=panel.MONITOR_SERVICES,
                                          MONITOR_TIMERS=panel.MONITOR_TIMERS):
            old = [unit for unit in panel.UNITS if "backups" not in unit and "python-worker" not in unit and "component-worker" not in unit and "site-data-worker" not in unit and "hosting-worker" not in unit and "firewall-status" not in unit and "site-backup-worker" not in unit]
            release.publish_manifest(self.manifest, {"units": dict.fromkeys(old)})
            conflict = panel.UNIT_DIR / "vps-control-backups.service"
            conflict.write_text("unmanaged")
            with self.assertRaises(RuntimeError):
                panel.select_installed_units()
            conflict.unlink()
            panel.select_installed_units()
            self.assertEqual(list(panel.UNITS), old)
            self.assertNotIn("vps-control-backups.timer", panel.MONITOR_TIMERS)

    def test_update(self):
        (self.p.SOURCE/"BUILD").write_text("000052")
        backup = release.transition("update", self.p)
        self.assertEqual(release.build(backup/"app"), 51)
        self.assertEqual(release.build(self.p.APP), 52)

    def test_update_under_private_worker_umask(self):
        (self.p.SOURCE/"BUILD").write_text("000052")
        old=os.umask(0o077)
        try:release.transition("update",self.p)
        finally:os.umask(old)
        self.assertEqual(self.p.APP.stat().st_mode&0o777,0o755)
        self.assertEqual((self.p.APP/"agent/src").stat().st_mode&0o777,0o755)
        self.assertEqual((self.p.APP/"agent/src/metrics_history.py").stat().st_mode&0o777,0o644)
        self.assertEqual((self.p.APP/"src/public/index.php").stat().st_mode&0o777,0o644)
        self.assertEqual(self.p.APP.parent.joinpath(".vps-control-releases").stat().st_mode&0o777,0o700)

    def test_firewall_status_pair_and_rollback(self):
        self.p.FIREWALL_STATUS_UNITS=("vps-control-firewall-status.service","vps-control-firewall-status.timer")
        self.p.MONITORS=("vps-control-firewall-status",)
        self.p.systemctl.return_value=Mock(stdout="not-found\n")
        (self.p.SOURCE/"BUILD").write_text("000052")
        with unittest.mock.patch.object(release,"FIREWALL_STATUS_STATE",self.p.APP.parent/"firewall-state"):
            release.transition("update",self.p)
            self.assertEqual(self.p.UNITS,("panel.service",*self.p.FIREWALL_STATUS_UNITS))
            for name in self.p.FIREWALL_STATUS_UNITS:self.assertTrue((self.p.UNIT_DIR/name).is_file())
            release.transition("rollback",self.p)
            self.assertEqual(self.p.UNITS,("panel.service",))
            self.assertTrue(all(not (self.p.UNIT_DIR/name).exists() for name in self.p.FIREWALL_STATUS_UNITS))
            self.assertEqual(release.build(self.p.APP),51)

    def test_firewall_status_refuses_existing_state(self):
        self.p.FIREWALL_STATUS_UNITS=("vps-control-firewall-status.service","vps-control-firewall-status.timer")
        self.p.MONITORS=("vps-control-firewall-status",)
        self.p.systemctl.return_value=Mock(stdout="not-found\n")
        (self.p.SOURCE/"BUILD").write_text("000052")
        foreign=self.p.APP.parent/"firewall-state";foreign.mkdir();sentinel=foreign/"unknown";sentinel.write_text("preserve")
        with unittest.mock.patch.object(release,"FIREWALL_STATUS_STATE",foreign),self.assertRaises(RuntimeError):
            release.transition("update",self.p)
        self.p.stop_panel.assert_not_called();self.assertEqual(sentinel.read_text(),"preserve")
        self.assertEqual(release.build(self.p.APP),51)

    def test_dedicated_backup_pair_and_rollback(self):
        self.p.SITE_BACKUP_UNITS=("vps-control-site-backup-worker.service","vps-control-site-backup-worker.timer")
        self.p.MONITORS=("vps-control-site-backup-worker",)
        self.p.systemctl.return_value=Mock(stdout="not-found\n")
        (self.p.SOURCE/"BUILD").write_text("000052")
        with unittest.mock.patch.object(release,"SITE_BACKUP_STAGE",self.p.APP.parent/"stage"):
            release.transition("update",self.p)
            self.assertEqual(self.p.UNITS,("panel.service",*self.p.SITE_BACKUP_UNITS))
            release.transition("rollback",self.p)
            self.assertEqual(self.p.UNITS,("panel.service",))
            self.assertTrue(all(not (self.p.UNIT_DIR/name).exists() for name in self.p.SITE_BACKUP_UNITS))

    def test_log_timer_upgrade_and_rollback(self):
        self.p.SITE_LOG_UNITS=("vps-control-site-log-worker.service","vps-control-site-log-worker.timer")
        self.p.MONITORS=("vps-control-site-log-worker",)
        self.p.systemctl.return_value=Mock(stdout="not-found\n")
        (self.p.SOURCE/"BUILD").write_text("000052")
        release.transition("update",self.p)
        self.assertEqual(self.p.UNITS,("panel.service",*self.p.SITE_LOG_UNITS))
        release.transition("rollback",self.p)
        self.assertEqual(self.p.UNITS,("panel.service",))
        self.assertTrue(all(not (self.p.UNIT_DIR/name).exists() for name in self.p.SITE_LOG_UNITS))

    def test_hosting_upgrade_and_rollback(self):
        self.p.HOSTING_UNITS=("vps-control-hosting-worker.service","vps-control-hosting-worker.timer")
        self.p.MONITORS=("vps-control-hosting-worker",)
        self.p.systemctl.return_value=Mock(stdout="not-found\n")
        (self.p.SOURCE/"BUILD").write_text("000084")
        release.transition("update", self.p)
        self.assertEqual(self.p.UNITS,("panel.service",*self.p.HOSTING_UNITS))
        for name in self.p.HOSTING_UNITS:
            self.assertTrue((self.p.UNIT_DIR/name).is_file())
        release.transition("rollback", self.p)
        self.assertEqual(self.p.UNITS,("panel.service",))
        for name in self.p.HOSTING_UNITS:
            self.assertFalse((self.p.UNIT_DIR/name).exists())
        self.assertEqual(release.build(self.p.APP),51)

    def test_hosting_upgrade_recovers_failed_health(self):
        self.p.HOSTING_UNITS=("vps-control-hosting-worker.service","vps-control-hosting-worker.timer")
        self.p.MONITORS=("vps-control-hosting-worker",)
        self.p.systemctl.return_value=Mock(stdout="not-found\n")
        self.p.activate.side_effect=[RuntimeError("health"),None]
        (self.p.SOURCE/"BUILD").write_text("000084")
        with self.assertRaisesRegex(RuntimeError,"health"):
            release.transition("update",self.p)
        self.assertEqual(self.p.UNITS,("panel.service",))
        self.assertEqual(release.build(self.p.APP),51)
        self.assertTrue(all(not (self.p.UNIT_DIR/name).exists() for name in self.p.HOSTING_UNITS))

    def test_repair_uid_worker_and_rollback(self):
        name="vps-control-site-data-worker.service"
        path=self.p.UNIT_DIR/name
        old=b"[Service]\nNoNewPrivileges=yes\nCapabilityBoundingSet=CAP_SETUID\n"
        path.write_bytes(old)
        self.p.UNITS=("panel.service",name)
        self.p.MONITORS=("vps-control-site-data-worker",)
        release.publish_manifest(self.manifest, release.record(self.p.APP,[self.unit,path]))
        (self.p.SOURCE/"installer/templates"/name).write_bytes(old+release.UID_CAP)
        (self.p.SOURCE/"BUILD").write_text("000089")
        release.transition("update",self.p)
        self.assertEqual(path.read_bytes(),old+release.UID_CAP)
        release.transition("rollback",self.p)
        self.assertEqual(path.read_bytes(),old)
        self.assertEqual(release.build(self.p.APP),51)

    def test_uid_worker_rejects_unrelated_change(self):
        self.assertTrue(release.uid_worker_change(b"x\n",b"x\n"+release.UID_CAP))
        self.assertFalse(release.uid_worker_change(b"x\n",b"y\n"+release.UID_CAP))
        self.assertFalse(release.uid_worker_change(b"x\n",b"x\nAmbientCapabilities=CAP_SYS_ADMIN\n"))
        before=release.HOSTING_RW+release.UID_CAP
        after=release.TLS_RW+release.UID_CAP
        self.assertTrue(release.managed_worker_change("vps-control-hosting-worker.service",before,after))
        self.assertFalse(release.managed_worker_change("vps-control-site-data-worker.service",before,after))
        self.assertFalse(release.managed_worker_change("vps-control-hosting-worker.service",before,after+b"ReadWritePaths=/\n"))

    def test_hosting_timeout_migration_exact(self):
        name="vps-control-hosting-worker.service"
        before=b"[Service]\nTimeoutStartSec=210\nNoNewPrivileges=yes\n"
        after=before.replace(b"210",b"360")
        self.assertTrue(release.managed_worker_change(name,before,after))
        self.assertFalse(release.managed_worker_change(name,before,after.replace(b"360",b"999")))
        self.assertFalse(release.managed_worker_change(name,before,after+b"ReadWritePaths=/\n"))
        self.assertFalse(release.managed_worker_change("vps-control-site-data-worker.service",before,after))

    def test_hosting_timeout_update_and_rollback(self):
        name="vps-control-hosting-worker.service";path=self.p.UNIT_DIR/name
        self.p.UNITS=("panel.service",name);self.p.MONITORS=("vps-control-hosting-worker",)
        old=b"[Service]\nTimeoutStartSec=210\nNoNewPrivileges=yes\n"
        path.write_bytes(old)
        release.publish_manifest(self.manifest,release.record(self.p.APP,[self.unit,path]))
        (self.p.SOURCE/"installer/templates"/name).write_bytes(old.replace(b"210",b"360"))
        (self.p.SOURCE/"BUILD").write_text("000272")
        release.transition("update",self.p)
        self.assertEqual(path.read_bytes(),old.replace(b"210",b"360"))
        release.transition("rollback",self.p)
        self.assertEqual(path.read_bytes(),old)

    def test_unit_transfer_never_renames_across_mounts(self):
        import errno
        name="vps-control-hosting-worker.service";path=self.p.UNIT_DIR/name
        self.p.UNITS=("panel.service",name);self.p.MONITORS=("vps-control-hosting-worker",)
        old=b"[Service]\nTimeoutStartSec=210\nNoNewPrivileges=yes\n"
        path.write_bytes(old);path.chmod(0o644)
        release.publish_manifest(self.manifest,release.record(self.p.APP,[self.unit,path]))
        (self.p.SOURCE/"installer/templates"/name).write_bytes(old.replace(b"210",b"360"))
        (self.p.SOURCE/"BUILD").write_text("000274")
        rename=Path.rename
        def separate_mounts(source,dest):
            if (source.parent==self.p.UNIT_DIR)!=(Path(dest).parent==self.p.UNIT_DIR):
                raise OSError(errno.EXDEV,"cross-mount simulated")
            return rename(source,dest)
        with unittest.mock.patch.object(Path,"rename",separate_mounts):
            history=release.transition("update",self.p)
            self.assertEqual((history/name).read_bytes(),old)
            self.assertEqual(path.read_bytes(),old.replace(b"210",b"360"))
            release.transition("rollback",self.p)
            self.assertEqual(path.read_bytes(),old)
            self.assertEqual(path.stat().st_mode&0o777,0o644)

    def test_unit_archive_failure_preserves_exact_old_unit(self):
        name="vps-control-hosting-worker.service";path=self.p.UNIT_DIR/name
        self.p.UNITS=("panel.service",name);self.p.MONITORS=("vps-control-hosting-worker",)
        old=b"[Service]\nTimeoutStartSec=210\nNoNewPrivileges=yes\n"
        path.write_bytes(old)
        release.publish_manifest(self.manifest,release.record(self.p.APP,[self.unit,path]))
        (self.p.SOURCE/"installer/templates"/name).write_bytes(old.replace(b"210",b"360"))
        (self.p.SOURCE/"BUILD").write_text("000274")
        self.p.activate.side_effect=[RuntimeError("activation failed"),None]
        with self.assertRaisesRegex(RuntimeError,"activation failed"):
            release.transition("update",self.p)
        self.assertEqual(path.read_bytes(),old)
        self.assertEqual(release.build(self.p.APP),51)

    def test_explicit_rollback(self):
        (self.p.SOURCE/"BUILD").write_text("000052")
        release.transition("update", self.p)
        release.transition("rollback", self.p)
        self.assertEqual(release.build(self.p.APP), 51)
        with self.assertRaises(RuntimeError):
            release.transition("rollback", self.p)

    def test_corrupt_rollback(self):
        (self.p.SOURCE/"BUILD").write_text("000052")
        backup = release.transition("update", self.p)
        (backup/"app/BUILD").write_text("000001")
        self.p.stop_panel.reset_mock()
        with self.assertRaises(RuntimeError):
            release.transition("rollback", self.p)
        self.p.stop_panel.assert_not_called()

    def test_restore_on_failure(self):
        (self.p.SOURCE/"BUILD").write_text("000052")
        self.p.activate.side_effect = [RuntimeError("HTTPS"), None]
        with self.assertRaisesRegex(RuntimeError, "HTTPS"):
            release.transition("update", self.p)
        self.assertEqual(release.build(self.p.APP), 51)
        self.assertEqual(self.p.activate.call_count, 2)

    def test_repair(self):
        (self.p.APP/"src/public/index.php").unlink()
        release.transition("repair", self.p)
        self.assertTrue((self.p.APP/"src/public/index.php").is_file())

    def test_uninstall(self):
        backup = release.transition("uninstall", self.p)
        self.assertTrue((backup/self.unit.name).is_file())
        self.assertTrue(self.manifest.exists())
        self.assertFalse(self.p.APP.exists())

    def test_reinstall(self):
        release.transition("uninstall", self.p)
        release.transition("reinstall", self.p)
        self.assertEqual(release.build(self.p.APP), 51)
        self.assertEqual(self.unit.read_text(), "unit")

    def test_reinstall_tamper(self):
        backup = release.transition("uninstall", self.p)
        (backup/self.unit.name).write_text("changed")
        with self.assertRaises(RuntimeError):
            release.transition("reinstall", self.p)
        self.p.activate.assert_not_called()

    def test_reinstall_collision(self):
        release.transition("uninstall", self.p)
        self.p.listeners.return_value = ["busy"]
        with self.assertRaises(RuntimeError):
            release.transition("reinstall", self.p)
        self.assertFalse(self.p.APP.exists())

    def test_reinstall_retry(self):
        release.transition("uninstall", self.p)
        self.p.activate.side_effect = [RuntimeError("not ready"), None]
        with self.assertRaises(RuntimeError):
            release.transition("reinstall", self.p)
        self.assertFalse(self.p.APP.exists())
        release.transition("reinstall", self.p)
        self.assertTrue(self.p.APP.exists())

    def test_drift(self):
        self.unit.write_text("modified")
        with self.assertRaises(RuntimeError):
            release.transition("uninstall", self.p)
        self.p.stop_panel.assert_not_called()

    def test_link(self):
        (self.p.SOURCE/"src/bad").symlink_to(self.manifest)
        with self.assertRaises(RuntimeError):
            release.transition("repair", self.p)
        self.p.stop_panel.assert_not_called()


if __name__ == "__main__":
    unittest.main()
