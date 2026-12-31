"""Ownership-gated Cloudflare teardown; never adopt existing DNS.

The caller holds the same maintenance lock as publication and must record
its removal checkpoint before calling apply. No tokens or provider responses
are returned to the panel. A partial/inconclusive write is never auto-retried.
"""
import os
from pathlib import Path
from site_dns_ownership import STATE,DnsOwnership,removal_match,validate_ownership
from site_cloudflare_zone_policy import ZonePolicy
from site_cloudflare import Cloudflare
from site_hosting_transaction import require
from site_specs import SiteSpec


def preflight(target,policy,ips,ownership,client):
    value=validate_ownership(target,policy,ips,ownership)
    client.verify_zone();current={name:client.records(name) for name in target.names}
    eligible=[];absent=0
    for item in value["records"]:
        matches=[record for record in current[item["name"]] if record.get("id")==item["id"]]
        if not matches:absent+=1;continue
        require(len(matches)==1 and removal_match(item,matches[0]),"registro DNS de propriedade alterado; revisar")
        eligible.append(item)
    known={item["id"] for item in value["records"]}
    preserved=sum(1 for records in current.values() for item in records if item.get("id") not in known)
    return {"eligible":eligible,"absent":absent,"preserved":preserved}


def apply(target,ips,client,planned,*,confirm=False):
    require(confirm is True,"remocao DNS exige confirmacao")
    deleted=0;absent=planned["absent"]
    for item in planned["eligible"]:
        result=client.delete_owned(SiteSpec(target.site.slug,item["name"]),ips,item,confirm=True)
        require(result in {"deleted","already_absent"},"remocao DNS inconclusiva")
        deleted+=result=="deleted";absent+=result=="already_absent"
    return {"deleted":deleted,"already_absent":absent,"preserved":planned["preserved"]}


def prepare(target,ips,*,state=STATE):
    """No ownership file means no DNS access at all (legacy DNS preserved)."""
    path=Path(state)/(target.site.slug+".json")
    if not os.path.lexists(path):return None
    from site_cloudflare_registry import select_credentials
    config,token=select_credentials(list(target.names));policy=ZonePolicy.parse(config)
    value=DnsOwnership(target,policy,ips,state=state).read()
    require(value is not None,"propriedade DNS desapareceu")
    client=Cloudflare(token,policy.zone_id,policy.zone_name)
    return client,preflight(target,policy,ips,value,client)
