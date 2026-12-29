"""Inert Nginx TLS front-end for the administrative panel.

The internal panel remains restricted to loopback:18443. This renderer
does not install configuration, open ports, obtain certificates, or
change firewall/DNS. The installer must verify the port and certificate.
"""
import argparse
import ipaddress
import re

from site_specs import domain_name

PORTS = (2053, 2083, 2087, 2096, 8443)


def listeners(port, families, suffix=""):
    if not isinstance(families, (tuple, list)) or not families or any(type(x) is not int or x not in (4, 6) for x in families) or len(set(families)) != len(families):
        raise ValueError("familias de endereco invalidas")
    return "".join(f"    listen {port if family == 4 else '[::]:' + str(port)}{suffix};\n" for family in sorted(families))


def render(domain, port=8443, *, allow_ips=(), allow_public=False, families=(4,)):
    domain_name(domain)
    if type(port) is not int or port not in PORTS:
        raise ValueError("porta administrativa HTTPS invalida")
    if type(allow_public) is not bool or not isinstance(allow_ips, (tuple, list)) or len(allow_ips) > 32:
        raise ValueError("politica de acesso invalida")
    if allow_public == bool(allow_ips):
        raise ValueError("especifique IPs permitidos ou autorize acesso publico explicitamente")
    networks = []
    for address in allow_ips:
        if not isinstance(address, str):
            raise ValueError("IP permitido invalido")
        network = ipaddress.ip_network(address, strict=True)
        if network.prefixlen == 0:
            raise ValueError("rede universal proibida; use o modo publico explicito")
        networks.append(str(network))
    acl = "".join("        allow " + network + ";\n" for network in sorted(set(networks)))
    if networks:
        acl += "        deny all;\n"
    return (
        "server {\n" + listeners(port, families, " ssl default_server") +
        "    server_name _;\n    ssl_reject_handshake on;\n}\n\n"
        "server {\n" + listeners(port, families, " ssl") + f"    server_name {domain};\n"
        f"    ssl_certificate /etc/letsencrypt/live/{domain}/fullchain.pem;\n"
        f"    ssl_certificate_key /etc/letsencrypt/live/{domain}/privkey.pem;\n"
        "    ssl_protocols TLSv1.2 TLSv1.3;\n"
        "    server_tokens off;\n    client_max_body_size 4k;\n"
        f"    if ($host != {domain}) {{ return 444; }}\n"
        "    location = / { absolute_redirect off; return 302 /login; }\n"
        "    location / {\n"
        + acl +
        "        proxy_pass https://127.0.0.1:18443;\n"
        "        proxy_ssl_verify on;\n        proxy_ssl_name localhost;\n"
        "        proxy_ssl_server_name on;\n"
        "        proxy_ssl_trusted_certificate /etc/vps-control-panel/tls/ca.crt;\n"
        f"        proxy_set_header Host {domain};\n"
        "        proxy_set_header X-Real-IP $remote_addr;\n"
        "        proxy_set_header X-Forwarded-For $remote_addr;\n"
        "        proxy_set_header X-Forwarded-Proto https;\n"
        "        proxy_set_header X-Forwarded-Port $server_port;\n"
        "        proxy_redirect off;\n    }\n}\n")


def render_http_challenge(domain, webroot, *, families=(4,)):
    """Only serve HTTP-01; never expose the administrative backend on port 80."""
    domain_name(domain, local=False)
    if (not isinstance(webroot, str) or
            re.fullmatch(r"/var/lib/vps-control-acme/panel-[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?", webroot) is None
            or ".." in webroot):
        raise ValueError("webroot administrativo invalido")
    return (
        "server {\n" + listeners(80, families) + f"    server_name {domain};\n"
        "    location ^~ /.well-known/acme-challenge/ {\n"
        f"        root {webroot};\n"
        "        default_type text/plain;\n        try_files $uri =404;\n    }\n"
        "    location / { return 404; }\n}\n")


def render_legacy_rejection(domain, *, families=(4,)):
    """Reject the retired administrative hostname on normal HTTPS (other hosts unaffected)."""
    domain_name(domain, local=False)
    return ("server {\n" + listeners(443, families, " ssl") + f"    server_name {domain};\n"
            "    ssl_reject_handshake on;\n}\n")


def main():
    parser = argparse.ArgumentParser(description="Gerar candidato de proxy HTTPS administrativo, sem instalar")
    parser.add_argument("domain")
    parser.add_argument("--port", type=int, choices=PORTS, default=8443)
    parser.add_argument("--allow-ip", action="append", default=[])
    parser.add_argument("--allow-public", action="store_true")
    parser.add_argument("--webroot", help="incluir HTTP-01 exclusivo")
    parser.add_argument("--reject-standard-port", action="store_true", help="recusar TLS do hostname administrativo na 443")
    args = parser.parse_args()
    try:
        result = render(args.domain, args.port, allow_ips=args.allow_ip, allow_public=args.allow_public)
        if args.webroot:
            result = render_http_challenge(args.domain, args.webroot) + "\n" + result
        if args.reject_standard_port:
            result += "\n" + render_legacy_rejection(args.domain)
        print(result, end="")
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
