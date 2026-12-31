"""Bounded DNS inventory for a previously validated site domain."""

import ipaddress
import http.client
import json
import ssl
from urllib.parse import urlencode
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
                # glibc may synthesize ::ffff:A.B.C.D for ahostsv6 when the
                # domain has only an A record. It is not a published AAAA.
                if parsed.version == family and not (family == 6 and parsed.ipv4_mapped):
                    addresses.add(str(parsed))
        result[str(family)] = {
            "status": "resolvido" if addresses else "sem_registro",
            "addresses": sorted(addresses),
        }
    return {"domain": site.domain, "A": result["4"], "AAAA": result["6"]}


# Fixed public DNS-over-HTTPS origins; no user-controlled network destination.
PUBLIC_RESOLVERS=(("cloudflare-dns.com","/dns-query"),("dns.google","/resolve"))


def public_answer(value,name,version):
    kind=1 if version==4 else 28
    if (not isinstance(value,dict) or type(value.get("Status")) is not int or value["Status"] not in (0,3)
            or value.get("TC") is not False or not isinstance(value.get("Question"),list) or len(value["Question"])!=1):
        raise ValueError("resposta DNS publica inconclusiva")
    question=value["Question"][0]
    if not isinstance(question,dict) or question.get("type")!=kind or str(question.get("name","")).rstrip(".").lower()!=name:
        raise ValueError("pergunta DNS divergente")
    records=value.get("Answer",[])
    if not isinstance(records,list) or len(records)>32 or (value["Status"]==3 and records):
        raise ValueError("resposta DNS inesperada")
    addresses=set()
    for record in records:
        if (not isinstance(record,dict) or record.get("type")!=kind
                or str(record.get("name","")).rstrip(".").lower()!=name or not isinstance(record.get("data"),str)):
            raise ValueError("alias ou resposta DNS divergente")
        address=ipaddress.ip_address(record["data"])
        if address.version!=version:raise ValueError("familia DNS divergente")
        addresses.add(str(address))
    return {"status":"resolvido" if addresses else "sem_registro","addresses":sorted(addresses)}


def _public_query(host,path,name,version,timeout):
    connection=http.client.HTTPSConnection(host,443,timeout=timeout,context=ssl.create_default_context())
    try:
        query=urlencode({"name":name,"type":"A" if version==4 else "AAAA"})
        connection.request("GET",path+"?"+query,headers={"Accept":"application/dns-json"})
        response=connection.getresponse();raw=response.read(65537)
        if response.status!=200 or len(raw)>65536:raise ValueError("resposta DNS indisponivel")
        return public_answer(json.loads(raw),name,version)
    finally:connection.close()


def lookup_public(site:SiteSpec,*,timeout:float=2.0):
    """Require agreement from two independent public DNS resolvers.

    Public hosting does not trust the VPS NSS cache, local hosts file or a
    single external answer. No redirects; exact owner and A/AAAA only. If either
    resolver is unreachable or disagrees, fail closed. Local sites never query.
    """
    if not isinstance(site,SiteSpec) or site.local or not 0<timeout<=3:
        raise ValueError("site publico obrigatorio")
    result={"domain":site.domain}
    for version,label in ((4,"A"),(6,"AAAA")):
        try:
            answers=[_public_query(host,path,site.domain,version,timeout) for host,path in PUBLIC_RESOLVERS]
            if answers[0]!=answers[1]:raise ValueError("resolvedores divergem")
            result[label]=answers[0]
        except (OSError,ValueError,http.client.HTTPException):
            result[label]={"status":"indisponivel","addresses":[]}
    return result
