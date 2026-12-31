"""Pure eligibility checks before any future public ACME operation.

This module never issues certificates or changes DNS, Nginx, or firewall rules.
"""

import ipaddress

from site_specs import SiteSpec


def _public_address(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError('endereço público inválido')
    try:
        address = ipaddress.ip_address(value)
    except ValueError as error:
        raise ValueError('endereço público inválido') from error
    if not address.is_global:
        raise ValueError('endereço não é global')
    return str(address)


def eligible(site: SiteSpec, expected_ips: set[str], dns: dict) -> dict:
    """Require validated inventory and exact public A/AAAA agreement.

    expected_ips must come from an independent, operator-approved inventory.
    dns must be the bounded result of site_dns.lookup for this same site.
    """
    if (not isinstance(site, SiteSpec) or site.local or
            site.domain.rsplit('.', 1)[-1] in {'test', 'invalid', 'example', 'internal', 'arpa', 'home', 'lan', 'onion'}):
        raise ValueError('site público validado obrigatório')
    if not isinstance(expected_ips, set) or not expected_ips:
        raise ValueError('inventário de IP público obrigatório')
    expected = {_public_address(item) for item in expected_ips}
    if not isinstance(dns, dict) or dns.get('domain') != site.domain:
        raise ValueError('resultado DNS não corresponde ao site')
    found = set()
    for name, version in (('A', 4), ('AAAA', 6)):
        answer = dns.get(name)
        if not isinstance(answer, dict) or answer.get('status') not in {'resolvido', 'sem_registro'}:
            raise ValueError('DNS indisponível ou incompleto')
        addresses = answer.get('addresses')
        if not isinstance(addresses, list) or len(addresses) > 32:
            raise ValueError('resposta DNS inválida')
        if (answer['status'] == 'resolvido') != bool(addresses):
            raise ValueError('estado DNS inconsistente')
        for value in addresses:
            parsed = _public_address(value)
            if ipaddress.ip_address(parsed).version != version or parsed in found:
                raise ValueError('família ou endereço DNS duplicado')
            found.add(parsed)
    if not found or found != expected:
        raise ValueError('DNS diverge do inventário de IP público')
    return {'domain': site.domain, 'addresses': sorted(found), 'challenge': 'http-01', 'port': 80}
