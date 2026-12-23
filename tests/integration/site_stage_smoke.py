"""Verify two staged Nginx sites without touching the installed configuration."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_specs import SiteSpec  # noqa: E402
from site_stage import stage, unstage  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="vps-site-stage-") as temp:
        root = Path(temp)
        root.chmod(0o700)
        for slug in ("alpha", "beta"):
            stage(root, SiteSpec(slug, f"{slug}.test", local=True))
        nginx = root / "nginx.conf"
        nginx.write_text(
            f"pid {root / 'nginx.pid'};\nerror_log stderr;\n"
            "events { worker_connections 16; }\nhttp {\naccess_log off;\n"
            f"include {root / 'etc/nginx/sites-available/vps-site-alpha.conf'};\n"
            f"include {root / 'etc/nginx/sites-available/vps-site-beta.conf'};\n"
            "}\n", encoding="utf-8",
        )
        result = subprocess.run(
            ["/usr/sbin/nginx", "-t", "-p", str(root) + "/", "-c", str(nginx)],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if result.returncode:
            raise SystemExit("FALHA nginx -t: " + result.stderr)
        print("OK sintaxe Nginx para dois sites isolados em staging")
        unstage(root, "alpha")
        if not (root / "var/lib/vps-control-sites/beta.json").is_file():
            raise SystemExit("FALHA: rollback afetou o segundo site")
        unstage(root, "beta")
        print("RESULTADO: staging, configuração Nginx e rollback isolado validados; serviços preservados.")


if __name__ == "__main__":
    main()
