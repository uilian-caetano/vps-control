"""Inert HTTPS hosting candidate derived from the current HTTP hosting plan."""
from dataclasses import replace
from site_hosting_plan import plan as http_plan, _public_server
from site_acme_plan import _EMAIL


def plan(site, domains, expected_ips, dns_by_domain, occupied_domains, *, contact=None):
    http = http_plan(site, domains, expected_ips, dns_by_domain, occupied_domains)
    if len(http["domains"]) > 10:
        raise ValueError("limite de dez nomes em certificado gerenciado")
    if contact is not None and (not isinstance(contact, str) or len(contact) > 254
                                or not _EMAIL.fullmatch(contact) or ".." in contact):
        raise ValueError("contato ACME invalido")
    slug = site.slug
    root = "/var/lib/vps-control-acme/challenges/" + slug
    lineage = "/etc/letsencrypt/live/vps-control-" + slug
    challenge = ("    location ^~ /.well-known/acme-challenge/ {\n"
                 f"        root {root};\n"
                 "        default_type text/plain;\n"
                 "        try_files $uri =404;\n"
                 "    }\n")
    marker = "    location / { try_files $uri $uri/ =404; }\n"
    tls = (f"    ssl_certificate {lineage}/fullchain.pem;\n"
           f"    ssl_certificate_key {lineage}/privkey.pem;\n"
           "    ssl_protocols TLSv1.2 TLSv1.3;\n")
    challenges, secure = [], []
    for name in http["domains"]:
        server = _public_server(replace(site, domain=name), http["addresses"])
        if server.count(marker) != 1 or server.count("    server_name ") != 1:
            raise RuntimeError("modelo HTTP divergente")
        challenges.append(server.replace(marker, challenge + marker, 1))
        secure.append(server.replace("    listen 80;\n", "    listen 443 ssl;\n", 1)
                      .replace("    listen [::]:80;\n", "    listen [::]:443 ssl;\n", 1)
                      .replace("    server_name ", tls + "    server_name ", 1))
    cmd = ["/usr/bin/certbot", "certonly", "--webroot", "--webroot-path", root,
           "--cert-name", "vps-control-" + slug, "--non-interactive", "--agree-tos",
           "--keep-until-expiring"]
    for name in http["domains"]:
        cmd.extend(["--domain", name])
    if contact is not None:
        cmd.extend(["--email", contact])
    file = "etc/nginx/sites-available/vps-site-" + slug + ".conf"
    return {"slug": slug, "domains": http["domains"], "addresses": http["addresses"],
            "webroot": root, "lineage": lineage, "nginx_file": file,
            "original": http["files"][file], "challenge_http": "\n".join(challenges),
            "https": "\n".join(challenges + secure), "command": tuple(cmd)}
