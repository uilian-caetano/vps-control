"""Zone-scoped authority; legacy exact allowlists never expand implicitly."""
from dataclasses import dataclass
import re
from site_specs import domain_name

ID=re.compile(r"[0-9a-f]{32}\Z")

@dataclass(frozen=True)
class ZonePolicy:
    zone_id: str
    zone_name: str
    mode: str
    allowed_domains: frozenset[str]

    @classmethod
    def parse(cls,config):
        if not isinstance(config,dict) or set(config) not in ({"zone_id","zone_name","allowed_domains"},
                 {"zone_id","zone_name","allowed_domains","mode"}):
            raise ValueError("configuracao de zona invalida")
        zid=config["zone_id"];zone=domain_name(config["zone_name"]);mode=config.get("mode","allowlist")
        names=config["allowed_domains"]
        if (not isinstance(zid,str) or not ID.fullmatch(zid) or mode not in ("allowlist","zone")
                or not isinstance(names,list) or len(names)>100 or (mode=="allowlist" and not names)):
            raise ValueError("politica Cloudflare invalida")
        values=[domain_name(name) for name in names]
        if len(set(values))!=len(values) or any(name!=zone and not name.endswith("."+zone) for name in values):
            raise ValueError("nomes fora da zona ou duplicados")
        return cls(zid,zone,mode,frozenset(values))

    def covers(self,name):
        name=domain_name(name)
        return name==self.zone_name or name.endswith("."+self.zone_name)

    def permits(self,name):
        return self.covers(name) and (self.mode=="zone" or name in self.allowed_domains)


def select_zone(configs,names):
    """Choose the most specific actual zone; never fall back around a refusal.

    One publication initially requires all names to be in a single zone.
    Only explicitly configured zone-mode credentials permit later site creation.
    """
    zones=[ZonePolicy.parse(item) for item in configs]
    if not zones or len(zones)>50 or len({z.zone_name for z in zones})!=len(zones) or len({z.zone_id for z in zones})!=len(zones):
        raise ValueError("inventario de zonas invalido")
    if not isinstance(names,(tuple,list)) or not 1<=len(names)<=10 or len(set(names))!=len(names):
        raise ValueError("nomes de publicacao invalidos")
    selected=[]
    for name in names:
        matching=[z for z in zones if z.covers(name)]
        if not matching:raise ValueError("zona nao configurada")
        zone=max(matching,key=lambda z:len(z.zone_name))
        if not zone.permits(name):raise ValueError("nome nao autorizado nesta zona")
        selected.append(zone)
    if len(set(selected))!=1:raise ValueError("aliases em zonas distintas exigem revisao")
    return selected[0]
