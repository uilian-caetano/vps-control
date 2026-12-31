"""Record DNS ownership only after an independently confirmed creation.

No DELETE operation here. A later removal adapter must independently verify
site identity, zone and exact record ID/value before deletion; missing or
preexisting records never become owned merely because they match an address.
"""
import ipaddress
import json
import os
from pathlib import Path
import stat
from site_cloudflare_zone_policy import ZonePolicy,ID
from site_publication_plan import PublicationTarget
from site_hosting_transaction import directory,journal,require

STATE=Path("/var/lib/vps-control-hosting/dns-owned")
KEYS={"id","zone_id","type","name","content","ttl","proxied"}


def verify_record(target,policy,ips,record):
    require(isinstance(target,PublicationTarget) and not target.site.local and isinstance(policy,ZonePolicy)
            and isinstance(record,dict) and set(record)==KEYS and record["zone_id"]==policy.zone_id
            and isinstance(record["id"],str) and ID.fullmatch(record["id"])
            and record["name"] in target.names and policy.permits(record["name"])
            and record["proxied"] is False and type(record["ttl"]) is int and record["ttl"]==300,
            "registro DNS nao pertence ao site aprovado")
    ip=ipaddress.ip_address(record["content"])
    require(ip.is_global and str(ip)==record["content"] and str(ip) in ips
            and record["type"]==("A" if ip.version==4 else "AAAA"),"endereco DNS divergente")
    return record


def validate_ownership(target,policy,ips,value):
    require(isinstance(value,dict) and set(value)=={"fingerprint","records"}
            and value["fingerprint"]==target.fingerprint and isinstance(value["records"],list)
            and len(value["records"])<=40,"inventario DNS privado divergente")
    ids=set();records=set()
    for item in value["records"]:
        verify_record(target,policy,ips,item)
        key=(item["name"],item["type"],item["content"])
        require(item["id"] not in ids and key not in records,"registro DNS duplicado; revisar")
        ids.add(item["id"]);records.add(key)
    return value


def append_record(target,policy,ips,previous,record):
    verify_record(target,policy,ips,record)
    if previous is None:previous={"fingerprint":target.fingerprint,"records":[]}
    validate_ownership(target,policy,ips,previous)
    require(len(previous["records"])<40,"limite DNS privado")
    return validate_ownership(target,policy,ips,{"fingerprint":target.fingerprint,"records":[*previous["records"],record]})


def removal_match(owned,current):
    """Return true only if a live record exactly matches its ownership proof."""
    return isinstance(owned,dict) and set(owned)==KEYS and isinstance(current,dict) and all(
        current.get(key)==owned[key] for key in KEYS-{"zone_id"})


class DnsOwnership:
    def __init__(self,target,policy,ips,state=STATE):
        require(os.name=="posix" and os.geteuid()==0,"requer root")
        self.target=target;self.policy=policy;self.ips=ips;self.state=Path(state)
        directory(self.state.parent,private=True)
        self.state.mkdir(mode=0o700,exist_ok=True);directory(self.state,private=True)
        self.path=self.state/(target.site.slug+".json")

    def read(self):
        try:fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except FileNotFoundError:return None
        try:
            info=os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600
                    and 1<=info.st_size<=32768,"diario DNS inseguro")
            raw=os.read(fd,32769);require(len(raw)==info.st_size,"diario DNS alterado")
            return validate_ownership(self.target,self.policy,self.ips,json.loads(raw))
        finally:os.close(fd)

    def record(self,record):
        # The caller holds the global hosting maintenance lock across DNS writes.
        previous=self.read();value=append_record(self.target,self.policy,self.ips,previous,record)
        journal(self.path,value,initial=previous is None)
