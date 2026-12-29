"""Bounded Cloudflare DNS integration for explicitly approved zone/site/IP inventories.

No credentials or responses are logged. Only creation of absent DNS-only A/AAAA
records is supported; existing records are never changed or deleted.
"""
import http.client
import ipaddress
import json
import re
import ssl
from urllib.parse import urlencode

from site_specs import SiteSpec, domain_name

_ID = re.compile(r"[0-9a-f]{32}\Z")
_TOKEN = re.compile(r"[A-Za-z0-9_-]{20,200}\Z")
_LIMIT = 1024 * 1024


class CloudflareError(RuntimeError):
    pass


class Cloudflare:
    """Fixed HTTPS origin, no redirects, no proxy or arbitrary URLs."""

    def __init__(self, token, zone_id, zone_name):
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise ValueError("token Cloudflare invalido")
        if not isinstance(zone_id, str) or not _ID.fullmatch(zone_id):
            raise ValueError("identificador de zona invalido")
        self._token = token
        self._zone_id = zone_id
        self.zone_name = domain_name(zone_name)

    def _request(self, method, suffix, query=None, body=None):
        connection = http.client.HTTPSConnection(
            "api.cloudflare.com", 443, timeout=10, context=ssl.create_default_context())
        path = "/client/v4/zones/" + self._zone_id + suffix
        if query:
            path += "?" + urlencode(query)
        try:
            connection.request(method, path,
                               body=None if body is None else json.dumps(body).encode("utf-8"),
                               headers={"Authorization": "Bearer " + self._token,
                                        "Content-Type": "application/json",
                                        "Accept": "application/json"})
            response = connection.getresponse()
            raw = response.read(_LIMIT + 1)
            if response.status not in (200, 201) or len(raw) > _LIMIT:
                raise CloudflareError("resposta Cloudflare recusada")
            value = json.loads(raw)
            if not isinstance(value, dict) or value.get("success") is not True:
                raise CloudflareError("operacao Cloudflare recusada")
            return value
        except (OSError, ValueError, http.client.HTTPException):
            # Do not leak URLs, tokens, response bodies, or server diagnostics.
            raise CloudflareError("comunicacao Cloudflare inconclusiva") from None
        finally:
            connection.close()

    def verify_zone(self):
        result = self._request("GET", "").get("result")
        if (not isinstance(result, dict) or result.get("id") != self._zone_id
                or result.get("name") != self.zone_name or result.get("status") != "active"):
            raise CloudflareError("zona Cloudflare nao corresponde a zona aprovada")

    def records(self, name):
        if name != self.zone_name and not name.endswith("." + self.zone_name):
            raise ValueError("nome fora da zona aprovada")
        domain_name(name)
        response = self._request("GET", "/dns_records", {"name.exact": name, "per_page": 100})
        records = response.get("result")
        info = response.get("result_info")
        if (not isinstance(records, list) or len(records) > 100
                or not isinstance(info, dict) or info.get("total_count") != len(records)
                or info.get("total_pages") not in (0, 1) or info.get("cursor")
                or any(not isinstance(record, dict) or record.get("name") != name for record in records)):
            raise CloudflareError("inventario DNS incompleto ou inesperado")
        return records

    def plan(self, site, approved_ips):
        """Validate the exact site and origin; return only missing records."""
        if not isinstance(site, SiteSpec) or site.local:
            raise ValueError("site publico validado obrigatorio")
        if not isinstance(approved_ips, set) or not 1 <= len(approved_ips) <= 4:
            raise ValueError("inventario independente de IP obrigatorio")
        expected = {(str(ipaddress.ip_address(ip)), ipaddress.ip_address(ip).version)
                    for ip in approved_ips if isinstance(ip, str)}
        if len(expected) != len(approved_ips) or any(not ipaddress.ip_address(ip).is_global for ip, _ in expected):
            raise ValueError("IP de origem invalido")
        self.verify_zone()
        existing = set()
        for record in self.records(site.domain):
            kind = record.get("type")
            if kind in ("CNAME", "NS", "HTTPS", "SVCB"):
                raise CloudflareError("registro DNS conflitante; revisar manualmente")
            if kind in ("A", "AAAA"):
                try:
                    ip = ipaddress.ip_address(record.get("content"))
                except ValueError:
                    raise CloudflareError("registro de endereco invalido") from None
                key = (str(ip), ip.version)
                if (key not in expected or kind != ("A" if ip.version == 4 else "AAAA")
                        or record.get("proxied") is not False or key in existing):
                    raise CloudflareError("endereco existente diverge; revisar manualmente")
                existing.add(key)
        return [{"type": "A" if v == 4 else "AAAA", "name": site.domain,
                 "content": ip, "ttl": 300, "proxied": False}
                for ip, v in sorted(expected - existing)]

    def create_missing(self, site, approved_ips, *, confirm=False, on_created=None):
        """Re-plan on each creation; never retry an inconclusive write automatically."""
        if confirm is not True or (on_created is not None and not callable(on_created)):
            raise ValueError("confirmacao explicita obrigatoria")
        created = []
        for _ in range(4):
            missing = self.plan(site, approved_ips)
            if not missing:
                return created
            record = missing[0]
            result = self._request("POST", "/dns_records", body=record).get("result")
            if (not isinstance(result, dict) or not _ID.fullmatch(str(result.get("id")))
                    or any(result.get(k) != record[k] for k in ("type", "name", "content", "proxied"))):
                raise CloudflareError("criacao inconclusiva; revisar o DNS antes de repetir")
            created.append(result["id"])
            if record in self.plan(site, approved_ips):
                raise CloudflareError("criacao nao confirmada; revisar manualmente")
            if on_created is not None:
                matches=[item for item in self.records(site.domain) if item.get("id")==result["id"]]
                if len(matches)!=1 or any(matches[0].get(k)!=v for k,v in record.items()):
                    raise CloudflareError("identidade de DNS criado inconclusiva; revisar")
                # Only a newly created record with independently verified ID
                # is eligible for ownership. Preexisting records are never adopted.
                on_created({**record,"id":result["id"],"zone_id":self._zone_id})
        if self.plan(site, approved_ips):
            raise CloudflareError("inventario DNS alterado durante criacao")
        return created


    def delete_owned(self,site,approved_ips,owned,*,confirm=False):
        """Delete only a previously recorded exact DNS-only A/AAAA identity.

        Caller verifies private ownership fingerprint and explicit removal consent.
        A matching value with a different ID is not owned. A changed record is
        never overwritten or deleted. An uncertain response requires review.
        """
        from site_dns_ownership import KEYS,removal_match
        if (confirm is not True or not isinstance(site,SiteSpec) or site.local
                or not isinstance(owned,dict) or set(owned)!=KEYS or owned["zone_id"]!=self._zone_id
                or owned["name"]!=site.domain or not isinstance(owned["id"],str) or not _ID.fullmatch(owned["id"])
                or owned["proxied"] is not False or type(owned["ttl"]) is not int or owned["ttl"]!=300
                or not isinstance(approved_ips,set) or not isinstance(owned["content"],str) or owned["content"] not in approved_ips):
            raise ValueError("remocao DNS nao autorizada")
        ip=ipaddress.ip_address(owned["content"])
        if not ip.is_global or str(ip)!=owned["content"] or owned["type"]!=("A" if ip.version==4 else "AAAA"):
            raise ValueError("registro DNS divergente")
        self.verify_zone()
        records=self.records(site.domain)
        matches=[record for record in records if record.get("id")==owned["id"]]
        if not matches:return "already_absent"
        if len(matches)!=1 or not removal_match(owned,matches[0]):
            raise CloudflareError("registro DNS alterado; revisar manualmente")
        result=self._request("DELETE","/dns_records/"+owned["id"]).get("result")
        if not isinstance(result,dict) or result.get("id")!=owned["id"]:
            raise CloudflareError("remocao inconclusiva; revisar antes de repetir")
        if any(record.get("id")==owned["id"] for record in self.records(site.domain)):
            raise CloudflareError("remocao nao confirmada; revisar manualmente")
        return "deleted"
