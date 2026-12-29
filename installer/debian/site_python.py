"""Generate isolated socket-activated Python services for validated sites."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_specs import SiteSpec


@dataclass(frozen=True)
class PythonSite:
    site: SiteSpec
    protocol: str
    entry: str
    memory: int = 192
    cpu: int = 50

    def __post_init__(self):
        if not isinstance(self.site, SiteSpec) or self.protocol not in ("wsgi", "asgi"):
            raise ValueError("site ou protocolo inválido")
        identifier = r"[A-Za-z_][A-Za-z_0-9]*"
        if len(self.entry) > 160 or not re.fullmatch(rf"{identifier}(?:\.{identifier})*:{identifier}", self.entry):
            raise ValueError("entrada inválida")
        if type(self.memory) != int or not 96 <= self.memory <= 4096:
            raise ValueError("memória inválida")
        if type(self.cpu) != int or not 10 <= self.cpu <= 200:
            raise ValueError("CPU inválida")

    @property
    def name(self):
        return "vps-python-" + self.site.slug

    @property
    def socket(self):
        return "/run/" + self.name + ".sock"

    def command(self):
        root=f"/srv/vps-control/sites/{self.site.slug}/app"
        if self.protocol == "asgi":
            return [root+"/.venv/bin/python3", "-I", "-B", "-m", "uvicorn", self.entry, "--app-dir", root,
                    "--fd", "3", "--no-proxy-headers", "--no-access-log"]
        return [root+"/.venv/bin/python3", "-I", "-B", "-m", "gunicorn", "--chdir", root,
                "--workers", "1", "--bind", "fd://3", "--timeout", "30", self.entry]

    def render(self):
        root = f"/srv/vps-control/sites/{self.site.slug}/app"
        return {
            self.name+".socket": f"""[Unit]
Description=Python socket for {self.site.slug}
[Socket]
ListenStream={self.socket}
SocketUser=root
SocketGroup=www-data
SocketMode=0660
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
""",
            self.name+".service": f"""[Unit]
Description=Python application {self.site.slug}
Requires={self.name}.socket
After={self.name}.socket
StartLimitIntervalSec=60
StartLimitBurst=3
[Service]
Type=exec
User={self.site.user}
Group={self.site.user}
WorkingDirectory={root}
EnvironmentFile=/etc/vps-control-sites/python/{self.site.slug}.env
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart={' '.join(self.command())}
Restart=on-failure
RestartSec=5
MemoryMax={self.memory}M
CPUQuota={self.cpu}%
TasksMax=32
UMask=0077
PrivateTmp=yes
PrivateDevices=yes
ProtectHome=yes
ProtectSystem=strict
ReadWritePaths={self.site.data_root}
NoNewPrivileges=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX
StandardOutput=journal
StandardError=journal
""",
            self.name+".conf": f"""server {{
    listen 127.0.0.1:8080;
    server_name {self.site.domain};
    if ($host != {self.site.domain}) {{ return 444; }}
    client_max_body_size 2m;
    location / {{
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Forwarded "";
        proxy_set_header X-Forwarded-Host "";
        proxy_set_header X-Forwarded-SSL "";
        proxy_set_header X-Forwarded-Protocol "";
        proxy_read_timeout 35s;
        proxy_pass http://unix:{self.socket}:;
    }}
}}
"""}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("domain")
    parser.add_argument("protocol", choices=["wsgi","asgi"])
    parser.add_argument("entry")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    app = PythonSite(SiteSpec(args.slug, args.domain, local=True), args.protocol, args.entry)
    args.output.mkdir(mode=0o700)
    for name, body in app.render().items():
        with (args.output/name).open("x") as target:
            target.write(body)
