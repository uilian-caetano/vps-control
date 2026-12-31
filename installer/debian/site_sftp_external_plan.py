"""Pure staged plan and fixture-only rule renderer. No OS calls or live enable path."""
from ipaddress import IPv4Address
import hashlib
import json


def _address(value):
    if type(value) is not str or len(value) > 15:
        raise ValueError("IPv4 exato obrigatório")
    ip = IPv4Address(value)
    if (str(ip) != value or ip.is_loopback or ip.is_unspecified or ip.is_multicast
            or ip.is_link_local or ip.is_reserved or ip == IPv4Address("255.255.255.255")):
        raise ValueError("endereço não elegível")
    return str(ip)


def proposal(*, enabled, address=None, observed_addresses=(), clients=()):
    """Local-only is the only default. Inputs must be independently observed before use."""
    if type(enabled) is not bool or type(observed_addresses) not in (tuple,list) or type(clients) not in (tuple,list):
        raise ValueError("contrato inválido")
    if len(observed_addresses) > 64 or len(clients) > 16:
        raise ValueError("inventário excede limite")
    if not enabled:
        if address is not None or clients:
            raise ValueError("modo fechado não admite endpoint externo")
        value = {"enabled": False, "listen": ["127.0.0.1:2222"], "clients": [], "port": 2222}
    else:
        local = _address(address)
        observed = [_address(item) for item in observed_addresses]
        if len(observed) != len(set(observed)) or local not in observed:
            raise ValueError("endereço local não comprovado")
        allowed = [_address(item) for item in clients]
        if not allowed or len(allowed) != len(set(allowed)) or set(allowed) & set(observed):
            raise ValueError("clientes ausentes, duplicados ou locais")
        value = {"enabled": True, "listen": ["127.0.0.1:2222", local+":2222"],
                 "clients": [a+"/32" for a in sorted(allowed,key=IPv4Address)], "port": 2222}
    digest=hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    return {**value, "approval":digest}

def firewall_candidate(value):
    """Render a dedicated input chain for fixture review only.

    No changes to existing tables; return only exact inbound SFTP paths.
    A later executor must independently prove table ownership, interfaces,
    root service and actual protected endpoints before applying.
    """
    if type(value) is not dict or set(value)!={"enabled","listen","clients","port","approval"}:
        raise ValueError("plano inválido")
    if not value["enabled"] or type(value["listen"]) is not list or len(value["listen"])!=2 or type(value["clients"]) is not list:
        raise ValueError("modo externo não autorizado")
    if not all(type(c) is str and c.endswith("/32") for c in value["clients"]) or not isinstance(value["listen"][1],str) or not value["listen"][1].endswith(":2222"):
        raise ValueError("endpoint inválido")
    addr=value["listen"][1].removesuffix(":2222")
    canonical=proposal(enabled=True,address=addr,observed_addresses=[addr],
                       clients=[c.removesuffix("/32") for c in value["clients"]])
    if canonical!=value:raise ValueError("plano divergiu")
    clients=", ".join(c.removesuffix("/32") for c in value["clients"])
    return ("table inet cdns_sftp_ingress_fixture {\n"
            "  set clients4 { type ipv4_addr; elements = { "+clients+" }; }\n"
            "  chain input {\n"
            "    type filter hook input priority -10; policy accept;\n"
            '    iifname "lo" ip daddr 127.0.0.1 tcp dport 2222 counter return\n'
            "    ip daddr "+addr+" ip saddr @clients4 tcp dport 2222 counter return\n"
            "    tcp dport 2222 counter drop\n"
            "  }\n"
            "}\n")

def timed_fixture_batch(value, seconds, *, table_name="cdns_sftp_ingress_fixture"):
    """Exclusive disposable table setup with kernel-expiring origins.

    A production executor does not exist here. On expiry, the unchanged
    chain still drops port 2222 from external traffic; loopback stays valid.
    """
    firewall_candidate(value)
    if type(seconds) is not int or not 2<=seconds<=900:
        raise ValueError("prazo de ensaio inválido")
    if table_name not in ("cdns_sftp_ingress_fixture","vps_control_sftp_guard"):
        raise ValueError("tabela não reconhecida")
    prefix="inet "+table_name
    addr=value["listen"][1].removesuffix(":2222")
    elements=", ".join(c.removesuffix("/32")+" timeout "+str(seconds)+"s" for c in value["clients"])
    return "\n".join([
        "create table "+prefix,
        "add set "+prefix+" clients4 { type ipv4_addr; flags timeout; timeout "+str(seconds)+"s; }",
        "add element "+prefix+" clients4 { "+elements+" }",
        "add chain "+prefix+" input { type filter hook input priority -10; policy accept; }",
        'add rule '+prefix+' input iifname "lo" ip daddr 127.0.0.1 tcp dport 2222 counter return',
        "add rule "+prefix+" input ip daddr "+addr+" ip saddr @clients4 tcp dport 2222 counter return",
        "add rule "+prefix+" input tcp dport 2222 counter drop",
    ])+"\n"
