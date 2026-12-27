"""Static and CLI smoke tests; not a systemd/VPS installation test."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class LitePreviewTests(unittest.TestCase):
    def test_shell_syntax(self):
        subprocess.run(["bash", "-n", str(ROOT / "install.sh")], check=True)
        result = subprocess.run(["bash", str(ROOT / "install.sh"), "--help"], check=True, capture_output=True, text=True)
        self.assertIn("--doctor", result.stdout)

    def test_php_dashboard(self):
        app = ROOT / "src/public/index.php"
        subprocess.run(["php", "-l", str(app)], check=True)
        result = subprocess.run(["php", str(app)], check=True, capture_output=True, text=True, timeout=5)
        self.assertIn("VPS Control Lite", result.stdout)
        self.assertIn("RAM disponível", result.stdout)
        self.assertIn("PDO SQLite", result.stdout)

    def test_loopback_and_pool(self):
        nginx = (ROOT / "installer/lite/nginx.conf").read_text()
        self.assertEqual([line.strip() for line in nginx.splitlines() if line.strip().startswith("listen ")], ["listen 127.0.0.1:8080;"])
        self.assertIn("auth_basic_user_file", nginx)
        self.assertIn("fastcgi_pass_request_headers off", nginx)
        pool = (ROOT / "installer/lite/php-fpm.conf").read_text()
        self.assertIn("pm = ondemand", pool)
        self.assertIn("pm.max_children = 2", pool)
        self.assertIn("user = vps-control-panel", pool)
