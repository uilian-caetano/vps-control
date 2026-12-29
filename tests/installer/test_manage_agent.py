import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if sys.platform.startswith("linux"):
    from installer.debian import manage_agent as manager


class FakeSystem:
    def __init__(self, root):
        self.root = root
        self.accounts = None
        self.started = None
        self.fail_start = False
        self.pings = 0

    def names_exist(self):
        return self.accounts is not None

    def account_ids(self):
        return self.accounts

    def create_accounts(self, _config):
        self.accounts = {"agent": os.getuid(), "panel": 1000, "ipc": os.getgid()}
        return self.accounts

    def show(self, unit, field):
        path = self.root / manager.UNIT_DIR / unit
        if field == "LoadState":
            return "loaded" if path.exists() else "not-found"
        if field == "FragmentPath":
            return str(path) if path.exists() else ""
        return ""

    def ctl(self, action, *_units):
        if action == "start":
            if self.fail_start:
                raise RuntimeError("simulated activation failure")
            endpoint = self.root / manager.RUN_DIRECTORY / "agent.sock"
            self.started = socket.socket(socket.AF_UNIX)
            self.started.bind(str(endpoint))
            self.started.listen()
            endpoint.chmod(0o660)
        elif action == "is-enabled":
            return "enabled" if (self.root / manager.ENABLE_LINK).is_symlink() else "disabled"
        elif action == "stop" and self.started:
            self.started.close()
            self.started = None
            (self.root / manager.RUN_DIRECTORY / "agent.sock").unlink()

    def ping(self, _path, _uid):
        self.pings += 1


@unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux installer primitives")
class InstallationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="vps-i-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "var/lib").mkdir(parents=True)
        self.system = FakeSystem(self.root)
        self.addCleanup(self.system.ctl, "stop")

    def operation(self, name):
        install = manager.Installation(self.root, self.system)
        with install.locked():
            getattr(install, name)()
        return install.state

    def test_install_verify_rollback_and_retry(self):
        first = self.operation("install")
        self.assertEqual(first["phase"], "installed")
        self.assertTrue((self.root / manager.ENABLE_LINK).is_symlink())
        self.assertEqual(self.operation("install"), first)
        self.assertEqual(self.operation("rollback")["phase"], "absent")
        for path in manager.PAYLOADS:
            self.assertFalse((self.root / path).exists())
            self.assertFalse((self.root / path).is_symlink())
        self.assertEqual(self.system.account_ids(), first["accounts"])
        self.assertFalse((self.root / manager.RUN_DIRECTORY).exists())
        self.assertEqual(self.operation("install")["accounts"], first["accounts"])

    def test_refresh_code_and_restore(self):
        self.operation("install")
        target=self.root/manager.SERVER_CODE
        original=target.read_bytes()
        source=self.root/"candidate"/manager.FILES[manager.SERVER_CODE]
        source.parent.mkdir(parents=True)
        source.write_bytes(original+b"\n# revised fixture\n")
        with patch.object(manager,"REPO",self.root/"candidate"):
            state=self.operation("refresh_code")
        self.assertEqual(state["code_refresh"]["phase"],"complete")
        self.assertEqual(target.read_bytes(),source.read_bytes())
        self.operation("verify")
        restored=self.operation("restore_code")
        self.assertNotIn("code_refresh",restored)
        self.assertEqual(target.read_bytes(),original)
        self.operation("verify")

    def test_restore_interrupted_before_journal_update(self):
        import hashlib
        self.operation("install")
        target=self.root/manager.SERVER_CODE
        original=target.read_bytes()
        updated=original+b"\n# interrupted fixture\n"
        installation=manager.Installation(self.root,self.system)
        with installation.locked():
            backup=installation.state_dir/"server-test.py"
            backup.write_bytes(original)
            backup.chmod(0o600)
            installation.state["code_refresh"]={"backup":backup.name,
                "old":hashlib.sha256(original).hexdigest(),"new":hashlib.sha256(updated).hexdigest(),
                "phase":"prepared"}
            installation.save()
            candidate=target.with_name("new.py")
            candidate.write_bytes(updated)
            candidate.chmod(0o644)
            os.replace(candidate,target)
        self.operation("restore_code")
        self.assertEqual(target.read_bytes(),original)
        self.operation("verify")

    def test_refresh_code_rejects_drift(self):
        self.operation("install")
        target=self.root/manager.SERVER_CODE
        target.write_text("# administrator change\n")
        with self.assertRaisesRegex(RuntimeError,"alterado"):
            self.operation("refresh_code")
        self.assertEqual(target.read_text(),"# administrator change\n")
        self.assertIsNotNone(self.system.started)

    def test_preexisting_config_blocks_before_writes(self):
        config = self.root / "etc/sysusers.d/vps-control.conf"
        config.parent.mkdir(parents=True)
        config.write_text("administrator data\n")
        with self.assertRaisesRegex(RuntimeError, "destinos ocupados"):
            self.operation("install")
        self.assertEqual(config.read_text(), "administrator data\n")
        self.assertFalse((self.root / "opt/vps-control").exists())
        self.assertIsNone(self.system.accounts)

    def test_activation_failure_reverts_managed_files(self):
        self.system.fail_start = True
        with self.assertRaisesRegex(RuntimeError, "activation failure"):
            self.operation("install")
        self.assertFalse((self.root / manager.ENABLE_LINK).is_symlink())
        self.assertFalse((self.root / "opt/vps-control").exists())
        self.system.fail_start = False
        self.assertEqual(self.operation("install")["phase"], "installed")

    def test_rollback_preserves_edited_config_without_stopping_agent(self):
        self.operation("install")
        unit = self.root / manager.UNIT_DIR / manager.SOCKET
        unit.write_text("administrator change\n")
        with self.assertRaisesRegex(RuntimeError, "preservou arquivo alterado"):
            self.operation("rollback")
        self.assertEqual(unit.read_text(), "administrator change\n")
        self.assertIsNotNone(self.system.started)

    def test_racing_destination_is_not_overwritten(self):
        link = os.link
        target = self.root / "etc/systemd/system/vps-control-agent.socket"

        def concurrent_create(source, destination, **kwargs):
            if destination == target:
                target.write_text("new administrator configuration\n")
            return link(source, destination, **kwargs)

        with patch.object(os, "link", concurrent_create):
            with self.assertRaises(FileExistsError):
                self.operation("install")
        self.assertEqual(target.read_text(), "new administrator configuration\n")
        self.assertFalse((self.root / "opt/vps-control").exists())
        self.assertIsNone(self.system.accounts)

    def test_existing_service_identities_without_record_are_preserved(self):
        self.system.create_accounts(None)
        with self.assertRaisesRegex(RuntimeError, "nomes de contas"):
            self.operation("install")
        self.assertFalse((self.root / "opt/vps-control").exists())

    def test_interrupted_installation_recovers_from_journal(self):
        install = manager.Installation(self.root, self.system)
        with install.locked():
            install.state["phase"] = "installing"
            install.publish(next(iter(manager.FILES)), b"interrupted installation")
        with self.assertRaisesRegex(RuntimeError, "instalação interrompida"):
            self.operation("install")
        self.assertEqual(self.operation("rollback")["phase"], "absent")
        self.assertFalse((self.root / "opt/vps-control").exists())


if __name__ == "__main__":
    unittest.main()
