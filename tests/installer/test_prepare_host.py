import os
import shutil
import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from install_components import resolve
from prepare_host import changes, mask_new


class PrepareTests(unittest.TestCase):
    def test_components(self):
        base = {"bloqueios": [], "selecao": ["painel", "agente", "nginx", "sqlite", "php-fpm"]}
        self.assertEqual(resolve(base), ([], [], []))
        pkgs, units, paths = resolve(dict(base, selecao=["redis", "python"]))
        self.assertIn("redis-server", pkgs)
        self.assertIn("redis-server.service", units)
        self.assertIn("/var/lib/redis", paths)
        with self.assertRaises(RuntimeError):
            resolve(dict(base, selecao=["unexpected"]))
        with self.assertRaises(RuntimeError):
            resolve(dict(base, bloqueios=["port"]))

    def test_packages(self):
        self.assertEqual(changes("Inst nginx (1.0 Debian:13 [amd64])"), [("nginx", "1.0")])

    def test_reject(self):
        for line in ("Inst nginx [1.0] (2.0 Debian)", "Remv nginx", "Purg php",
                     "Inst openssh-server (1.0 Debian)", "Inst apache2 (1.0 Debian)"):
            with self.assertRaises(RuntimeError):
                changes(line)

    @unittest.skipUnless(shutil.which("dpkg"), "comparação de versões Debian")
    def test_sqlite_dependency_upgrade(self):
        output = """Inst libsqlite3-0 [3.46.1-7] (3.46.1-7+deb13u2 Debian:13.8/stable [amd64])
Inst nginx-common (1.26.3-3+deb13u12 Debian-Security:13/stable-security [all])
Inst nginx (1.26.3-3+deb13u12 Debian-Security:13/stable-security [amd64])
Inst php8.4-fpm (8.4.29-1~deb13u1 Debian-Security:13/stable-security [amd64])
Inst sqlite3 (3.46.1-7+deb13u2 Debian:13.8/stable [amd64])"""
        with self.assertRaises(RuntimeError):
            changes(output)
        self.assertEqual(changes(output, allow_sqlite_upgrade=True), [
            ("libsqlite3-0", "3.46.1-7+deb13u2"),
            ("nginx", "1.26.3-3+deb13u12"),
            ("nginx-common", "1.26.3-3+deb13u12"),
            ("php8.4-fpm", "8.4.29-1~deb13u1"),
            ("sqlite3", "3.46.1-7+deb13u2"),
        ])
        for bad in (
            output.splitlines()[0],
            output.replace("Inst sqlite3 (3.46.1-7+deb13u2", "Inst sqlite3 (3.46.1-7"),
            output.replace("[3.46.1-7]", "[3.46.1-7+deb13u3]"),
            output + "\nInst openssl [3.0.1] (3.0.2 Debian [amd64])",
            output + "\nRemv nginx",
        ):
            with self.assertRaises(RuntimeError):
                changes(bad, allow_sqlite_upgrade=True)

    @unittest.skipUnless(os.name == "posix", "máscaras Debian")
    def test_masks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fpm = root / "php8.4-fpm.service"
            fpm.write_text("original")
            mask_new([("nginx", "1")], root)
            self.assertEqual(os.readlink(root / "nginx.service"), "/dev/null")
            with self.assertRaises(FileExistsError):
                mask_new([("php8.4-fpm", "1")], root)
            self.assertEqual(fpm.read_text(), "original")


if __name__ == "__main__":
    unittest.main()
