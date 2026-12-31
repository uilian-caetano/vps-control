"""Pure administrative HTTPS plan; root adapter must independently validate live state."""
import hashlib
import ipaddress

from panel_public_proxy import PORTS, render, render_http_challenge, render_legacy_rejection
from site_public_policy import eligible
from site_specs import SiteSpec, domain_name


def plan(domain, port, approved_ips, dns, occupied_domains, occupied_ports, *,
         allow_ips=(), allow_public=False, webroot=None, reject_standard_port=True):
    domain_name(domain, local=False)
    if type(port) is not int or port not in PORTS:
        raise ValueError("porta administrativa invalida")
    if (not isinstance(occupied_domains, set) or any(not isinstance(v, str) for v in occupied_domains)
            or domain in {v.lower() for v in occupied_domains}):
        raise ValueError("dominio administrativo ocupado ou inventario invalido")
    if (not isinstance(occupied_ports, set) or any(type(v) is not int or not 1 <= v <= 65535 for v in occupied_ports)
            or port in occupied_ports):
        raise ValueError("porta administrativa ocupada ou inventario invalido")
    if type(reject_standard_port) is not bool:
        raise ValueError("politica da porta 443 invalida")
    addresses = eligible(SiteSpec("panel-public", domain), approved_ips, dns)["addresses"]
    families = sorted({ipaddress.ip_address(v).version for v in addresses})
    if webroot is None:
        webroot = "/var/lib/vps-control-acme/panel-" + hashlib.sha256(domain.encode("ascii")).hexdigest()[:24]
    challenge = render_http_challenge(domain, webroot, families=families)
    proxy = render(domain, port, allow_ips=allow_ips, allow_public=allow_public, families=families)
    config = challenge + "\n" + proxy
    if reject_standard_port:
        config += "\n" + render_legacy_rejection(domain, families=families)
    return {
        "domain":domain, "port":port, "addresses":addresses, "families":families,
        "webroot":webroot, "lineage":"/etc/letsencrypt/live/"+domain,
        "nginx_file":"etc/nginx/sites-available/vps-control-public-panel.conf",
        "challenge":challenge, "config":config, "requires_confirmation":True,
    }
