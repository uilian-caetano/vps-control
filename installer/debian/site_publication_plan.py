"""Pure identity and sequencing policy for one automatic site publication.

A new operation is authorized once for the exact inventory snapshot. The worker
must verify every fact independently, not accept browser-supplied completion flags.
"""
from dataclasses import dataclass
import hashlib
import json

from site_specs import SiteSpec, domain_name

STAGES=("reserve", "dns", "http", "ssl", "complete")
PYTHON_STAGES=("reserve","runtime","dns","http","ssl","complete")


@dataclass(frozen=True)
class PublicationTarget:
    id: int
    created_at: int
    site: SiteSpec
    names: tuple[str, ...]
    runtime: str = "php"

    def __post_init__(self):
        if (type(self.id) is not int or self.id < 1 or type(self.created_at) is not int
                or self.created_at < 1 or not isinstance(self.site,SiteSpec)
                or not isinstance(self.names,tuple) or not 1 <= len(self.names) <= 10
                or self.runtime not in ("php","python-wsgi","python-asgi")):
            raise ValueError("inventario invalido")
        names=tuple(sorted(domain_name(name,local=self.site.local) for name in self.names))
        if names != self.names or len(set(names)) != len(names) or self.site.domain not in names:
            raise ValueError("nomes divergentes")

    @property
    def fingerprint(self):
        value={"id":self.id,"created_at":self.created_at,"slug":self.site.slug,
               "domain":self.site.domain,"local":self.site.local,"names":self.names}
        if self.runtime!="php":value["runtime"]=self.runtime
        return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()


def stages_for(target):
    if not isinstance(target,PublicationTarget):raise ValueError("site invalido")
    return STAGES if target.runtime=="php" else PYTHON_STAGES


def successor(target,stage):
    stages=stages_for(target)
    if stage not in stages:raise ValueError("etapa invalida")
    if stage=="complete":return stage
    if target.site.local and stage==("reserve" if target.runtime=="php" else "runtime"):return "complete"
    return stages[stages.index(stage)+1]


def next_stage(target, state, *, account, dns, http, ssl, runtime_ready=None):
    """Return the first incomplete safe step; contradictory state fails closed.

    An active site must already have a verified HTTP journal. DNS changes are
    never silently attempted on an active site. TLS readiness tests include
    exact domain set and current certificate validity. Local sites stop after
    reservation and never contact Cloudflare/ACME.
    """
    if not isinstance(target,PublicationTarget) or state not in ("draft","reserved","active"):
        raise ValueError("estado de publicacao invalido")
    python=target.runtime!="php"
    if (python and type(runtime_ready) is not bool) or (not python and runtime_ready is not None):
        raise ValueError("evidencia de runtime divergente")
    if any(type(v) is not bool for v in (account,dns,http,ssl)):
        raise ValueError("evidencias invalidas")
    if (ssl and not http) or (http and (not account or state != "active")):
        raise ValueError("evidencias divergentes")
    if python and ((runtime_ready and (not account or state=="draft")) or (state=="active" and not runtime_ready)):
        raise ValueError("runtime Python sem conta ou prova")
    if state=="draft":
        if dns or http or ssl:
            raise ValueError("rascunho com publicacao inesperada")
        return "reserve"
    if not account:
        raise ValueError("conta reservada ausente")
    if target.site.local:
        if state!="reserved" or dns or http or ssl:
            raise ValueError("site local nao pode publicar na internet")
        return "runtime" if python and not runtime_ready else "complete"
    if state=="reserved":
        if python and not runtime_ready:return "runtime"
        return "http" if dns else "dns"
    if not dns or not http:
        raise ValueError("site ativo sem DNS/HTTP verificado; revisar")
    return "complete" if ssl else "ssl"
