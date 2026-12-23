"""Bounded DNS inventory for a previously validated site domain."""

import ipaddress
import subprocess

from site_specs import SiteSpec


def lookup(site: SiteSpec, *, timeout: float = 3.0) -> dict:
    """Return addresses only; never connect to a resolved address."""
    if not isinstance(site, SiteSpec) or not 0 < timeout <= 3:
        raise ValueError("consulta DNS inválida")
    result = {}
    for family, command in ((4, "ahostsv4"), (6, "ahostsv6")):
        try:
            process = subprocess.run(
                ["/usr/bin/getent", command, site.domain],
                capture_output=True, text=True, timeout=timeout, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            result[str(family)] = {"status": "indisponivel", "addresses": []}
            continue
        addresses = set()
        if process.returncode == 0:
            for line in process.stdout.splitlines()[:64]:
                token = line.split(maxsplit=1)[0] if line.split() else ""
                try:
                    parsed = ipaddress.ip_address(token)
                except ValueError:
                    continue
                if parsed.version == family:
                    addresses.add(str(parsed))
        result[str(family)] = {
            "status": "resolvido" if addresses else "sem_registro",
            "addresses": sorted(addresses),
        }
    return {"domain": site.domain, "A": result["4"], "AAAA": result["6"]}
