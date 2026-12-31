"""Plan public HTTP hosting for a reserved site, without changing a server.

The caller supplies independent, approved server addresses and DNS answers for
every name. No network, writes, service reloads or certificate issuance occur
here. Installation must still check the live Nginx inventory and syntax.
"""
from dataclasses import replace
import ipaddress
import hashlib
from site_public_policy import eligible
from site_specs import SiteSpec, domain_name


def _public_server(site: SiteSpec, addresses: list[str]) -> str:
    """Render exact host matches with a common root and isolated PHP pool."""
    families = {ipaddress.ip_address(value).version for value in addresses}
    listeners = ""
    if 4 in families:
        listeners += "    listen 80;\n"
    if 6 in families:
        listeners += "    listen [::]:80;\n"
    # Preserve legacy loopback template and its rollback digests.
    original = site.nginx_http()
    marker = "    listen 127.0.0.1:8080;\n"
    hidden = "    location ~ /\\. { deny all; }\n"
    php = "    location ~ \\.php$ {"
    if original.count(marker) != 1 or original.count(hidden) != 1 or original.count(php) != 1:
        raise RuntimeError("modelo HTTP divergente")
    # Regex locations are evaluated in declaration order. Dotfiles, including
    # hidden PHP scripts, must be refused before the PHP handler.
    return original.replace(marker, listeners, 1).replace(hidden, "", 1).replace(php, hidden + php, 1)


def plan(site: SiteSpec, domains: list[str], expected_ips: set[str],
         dns_by_domain: dict, occupied_domains: set[str], *, workers=2, private_logs=False) -> dict:
    """Return inert Nginx/PHP-FPM candidate files for a single public site.

    occupied_domains is the set of exact names already assigned elsewhere.
    Wildcard/default-server collisions, external configurations and live
    resource checks must be evaluated by the later activation transaction.
    """
    if not isinstance(site, SiteSpec) or site.local:
        raise ValueError("site publico obrigatorio")
    if not isinstance(domains, list) or not 1 <= len(domains) <= 100:
        raise ValueError("lista de dominios invalida")
    names = [domain_name(value) for value in domains]
    if len(set(names)) != len(names) or site.domain not in names:
        raise ValueError("dominios duplicados ou principal ausente")
    if not isinstance(occupied_domains, set) or not all(isinstance(x, str) for x in occupied_domains):
        raise ValueError("inventario de dominios obrigatorio")
    if set(names) & {value.lower() for value in occupied_domains}:
        raise ValueError("dominio ja atribuido")
    if not isinstance(dns_by_domain, dict) or set(dns_by_domain) != set(names):
        raise ValueError("DNS ausente ou excedente")
    addresses = None
    configs = []
    for name in [site.domain] + sorted(set(names) - {site.domain}):
        alias = replace(site, domain=name)
        result = eligible(alias, expected_ips, dns_by_domain[name])
        if addresses is not None and addresses != result["addresses"]:
            raise ValueError("DNS divergente entre dominios")
        addresses = result["addresses"]
        configs.append(_public_server(alias, addresses))
    filename = "vps-site-" + site.slug + ".conf"
    return {
        "slug": site.slug, "domains": [site.domain] + sorted(set(names) - {site.domain}),
        "addresses": addresses, "http_only": True, "requires_activation": True,
        "files": {"etc/nginx/sites-available/" + filename: "\n".join(configs),
                  "etc/php/8.4/fpm/pool.d/" + filename: site.fpm_pool(workers=workers,private_logs=private_logs)},
    }


def match_http_plan(site,domains,expected_ips,dns_by_domain,occupied_domains,record,*,status):
    """Match only exact known canonical variants to a root-verified journal.

    No untrusted config is interpreted as a template or adopted. Callers
    must still compare live files and links (or absence on rollback).
    """
    if status not in {"active","rolled_back"}:raise ValueError("estado HTTP invalido")
    for workers in (2,1):
        for private_logs in (False,True):
            candidate=plan(site,domains,expected_ips,dns_by_domain,occupied_domains,workers=workers,private_logs=private_logs)
            expected={"slug":site.slug,"domains":candidate["domains"],"status":status,
                      "enabled":"etc/nginx/sites-enabled/vps-site-"+site.slug+".conf",
                      "files":{name:hashlib.sha256(body.encode("ascii")).hexdigest()
                               for name,body in candidate["files"].items()}}
            if record==expected:return candidate,workers
    raise RuntimeError("diario HTTP sem variante canonica")
