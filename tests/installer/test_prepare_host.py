import os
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
