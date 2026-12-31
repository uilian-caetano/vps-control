"""Conservative checks and bounded readiness probe for the privileged hosting adapter."""
import http.client
import time
import re
import shlex

from site_specs import domain_name


def occupied_nginx_names(config: str) -> set[str]:
    """Extract exact names; reject wildcard and regex names until collision
    evaluation for those forms is implemented. Fail closed on malformed syntax.
    Nginx syntax must also be validated independently by nginx -t.
    """
    if not isinstance(config, str) or len(config) > 2 * 1024 * 1024:
        raise ValueError("configuracao Nginx extensa ou invalida")
    lexer = shlex.shlex(config, posix=True, punctuation_chars=";{}")
    lexer.whitespace_split = True
    lexer.commenters = "#"
    names = set()
    tokens = iter(lexer)
    for token in tokens:
        if token != "server_name":
            continue
        complete = False
        for value in tokens:
            if value.startswith(";"):
                complete = True
                break
            if value in ("", "_", "localhost"):
                continue
            if not value or any(c in value for c in ("*", "~", "$", "{", "}", "[", "]")):
                raise ValueError("server_name nao exato; revisao manual necessaria")
            # Leading-dot aliases are wildcard forms in Nginx.
            if value.startswith("."):
                raise ValueError("server_name nao exato; revisao manual necessaria")
            names.add(domain_name(value.lower(), local=True))
        if not complete:
            raise ValueError("server_name sem terminador")
    return names


def safe_pool_inventory(contents: list[str], user: str, socket: str) -> None:
    """Refuse an exact pool stanza or socket/users already declared elsewhere."""
    if len(contents) > 1000 or any(not isinstance(value, str) or len(value) > 1024 * 1024 for value in contents):
        raise ValueError("inventario FPM invalido")
    for text in contents:
        for line in text.splitlines():
            line = line.strip()
            if not line or line[0] in "#;":
                continue
            if re.match(r"^\s*\[\s*" + re.escape(user) + r"\s*\]", line) or user in line or socket in line:
                raise ValueError("pool, usuario ou socket FPM ja atribuido")


def wait_http_probe(address, domain, name, nonce, deadline):
    """Allow a bounded reload grace period; exact success is still required."""
    while time.monotonic() < deadline:
        connection = http.client.HTTPConnection(address, 80, timeout=min(3, max(0.05, deadline-time.monotonic())))
        try:
            connection.request("GET", "/" + name, headers={"Host": domain})
            result = connection.getresponse()
            if result.status == 200:
                if result.read(128) != nonce.encode("ascii"):
                    raise RuntimeError("probe HTTP/PHP divergente")
                return
            if result.status not in (404, 502, 503, 504):
                raise RuntimeError("probe HTTP/PHP divergente")
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(min(0.25, max(0, deadline-time.monotonic())))
    raise RuntimeError("probe HTTP/PHP indisponivel apos reload")
