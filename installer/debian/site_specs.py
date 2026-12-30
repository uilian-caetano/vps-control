"""Pure validation and configuration generation for a Debian 13 hosted site."""

from dataclasses import dataclass
import ipaddress
import re


_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
_SLUG = re.compile(r"[a-z][a-z0-9-]{1,18}[a-z0-9]\Z")


def domain_name(value: str, *, local: bool = False) -> str:
    if not isinstance(value, str) or value != value.lower() or len(value) > 253:
        raise ValueError("nome de domínio inválido")
    labels = value.split(".")
    if len(labels) < 2 or any(not _LABEL.fullmatch(label) for label in labels):
        raise ValueError("nome de domínio inválido")
    if labels[-1].isdigit() or value.endswith(".local") or value.endswith(".localhost"):
        raise ValueError("domínio reservado ou ambíguo")
    if not local and labels[-1] in {"test", "invalid", "example"}:
        raise ValueError("domínio reservado para testes")
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return value
    raise ValueError("endereço IP não é domínio")


@dataclass(frozen=True)
class SiteSpec:
    slug: str
    domain: str
    php_version: str = "8.4"
    local: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.slug, str) or not _SLUG.fullmatch(self.slug):
            raise ValueError("identificador de site inválido")
        domain_name(self.domain, local=self.local)
        if self.php_version != "8.4":
            raise ValueError("somente PHP 8.4 está disponível no Debian 13 DEV")

    @property
    def user(self) -> str:
        return "vps-site-" + self.slug

    @property
    def root(self) -> str:
        return "/srv/vps-control/sites/" + self.slug + "/public"

    @property
    def data_root(self) -> str:
        return "/srv/vps-control/sites/" + self.slug + "/data"

    @property
    def log_root(self) -> str:
        return "/srv/vps-control/sites/" + self.slug + "/log"

    @property
    def socket(self) -> str:
        return "/run/php/vps-site-" + self.slug + ".sock"

    def fpm_pool(self, *, workers=2, private_logs=False) -> str:
        if type(workers) is not int or workers not in (1,2) or type(private_logs) is not bool:
            raise ValueError("perfil PHP invalido")
        basedir=f"{self.root}:{self.data_root}" + (f":{self.log_root}" if private_logs else "") + ":/tmp"
        logging=(f"php_admin_flag[log_errors] = on\nphp_admin_value[error_log] = {self.log_root}/php-error.log\n" if private_logs else "")
        return (f"[{self.user}]\nuser = {self.user}\ngroup = {self.user}\n"
                f"listen = {self.socket}\nlisten.owner = www-data\nlisten.group = www-data\n"
                f"listen.mode = 0600\npm = ondemand\npm.max_children = {workers}\n"
                "pm.process_idle_timeout = 10s\npm.max_requests = 200\n"
                "request_terminate_timeout = 15s\nclear_env = yes\n"
                "security.limit_extensions = .php\n"
                "php_admin_flag[display_errors] = off\n"
                "php_admin_value[memory_limit] = 64M\n"
                f"php_admin_value[open_basedir] = {basedir}\n" + logging)

    def nginx_http(self) -> str:
        return ("server {\n    listen 127.0.0.1:8080;\n"
                f"    server_name {self.domain};\n    root {self.root};\n"
                f"    if ($host != {self.domain}) {{ return 444; }}\n"
                "    disable_symlinks on from=$document_root;\n"
                "    server_tokens off;\n"
                "    index index.php index.html;\n"
                "    location / { try_files $uri $uri/ =404; }\n"
                "    location ~ \\.php$ {\n        try_files $uri =404;\n"
                f"        fastcgi_pass unix:{self.socket};\n"
                "        include /etc/nginx/fastcgi_params;\n"
                "        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;\n"
                "    }\n    location ~ /\\. { deny all; }\n}\n")
