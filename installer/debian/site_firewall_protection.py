"""Protected origin IPs and official Cloudflare public source ranges.

Read-only helper for future root firewall plan/apply; no network rule change.
The admin origin must come from an independently proven direct/authenticated
server-side network boundary, never a submitted form, untrusted header or
arbitrary client input. If proof or public prefix feed is missing, refuse.
"""
import http.client,ipaddress,json,ssl
from site_hosting_transaction import require
from site_firewall_plan import validate
HOST="api.cloudflare.com";PATH="/client/v4/ips";LIMIT=16*1024

def unique(pairs):
    value=dict(pairs);require(len(value)==len(pairs),"lista Cloudflare duplicada")
    return value

def prefixes(values,version):
    require(type(values) is list and 1<=len(values)<=128,"lista Cloudflare inconclusiva")
    out=[]
    for row in values:
        require(type(row) is str and 0<len(row)<=49 and row==row.strip() and "%" not in row and "/" in row,"prefixo Cloudflare inconclusivo")
        net=ipaddress.ip_network(row,strict=True)
        require(net.version==version and net.network_address.is_global and net.broadcast_address.is_global
                and not net.is_multicast and net.prefixlen>=(8 if version==4 else 16)
                and str(net)==row,"prefixo Cloudflare inseguro")
        require(not any(net.overlaps(other) for other in out),"prefixos Cloudflare sobrepostos")
        out.append(net)
    return [str(net) for net in sorted(out,key=lambda n:(int(n.network_address),n.prefixlen))]

def parse(data):
    require(type(data) is bytes and 0<len(data)<=LIMIT,"resposta Cloudflare inválida")
    doc=json.loads(data,object_pairs_hook=unique)
    require(type(doc) is dict and doc.get("success") is True and doc.get("errors")==[]
            and type(doc.get("result")) is dict,"lista Cloudflare indisponível")
    value=doc["result"]
    return prefixes(value.get("ipv4_cidrs"),4)+prefixes(value.get("ipv6_cidrs"),6)

def cloudflare_ranges(*,connect=http.client.HTTPSConnection):
    conn=connect(HOST,443,timeout=5,context=ssl.create_default_context())
    try:
        conn.request("GET",PATH,headers={"User-Agent":"VPS-Control-QA","Accept":"application/json"})
        response=conn.getresponse();require(response.status==200,"lista Cloudflare indisponível")
        return parse(response.read(LIMIT+1))
    finally:conn.close()

def protected(admin,server_ips,proxy_ranges,*,origin_proved=False):
    require(origin_proved is True,"origem administrativa não comprovada")
    require(type(admin) is str and admin==admin.strip() and "%" not in admin,"origem administrativa inválida")
    origin=ipaddress.ip_address(admin)
    require(origin.is_global and not origin.is_multicast and getattr(origin,"ipv4_mapped",None) is None,"origem administrativa não é IP público direto") 
    require(type(server_ips) is list and 1<=len(server_ips)<=8,"IP do servidor não comprovado")
    addresses=[]
    for raw in server_ips:
        require(type(raw) is str and raw==raw.strip() and "%" not in raw,"IP do servidor inválido")
        ip=ipaddress.ip_address(raw);require(ip.is_global and not ip.is_multicast,"IP do servidor inválido");addresses.append(str(ip))
    require(type(proxy_ranges) is list and all(isinstance(row,str) and "/" in row for row in proxy_ranges),"lista de proxies inconclusiva")
    ranges=prefixes([row for row in proxy_ranges if ":" not in row],4)+prefixes([row for row in proxy_ranges if ":" in row],6)
    networks=[ipaddress.ip_network(raw) for raw in ranges]
    require(not any(origin in net for net in networks) and not any(ipaddress.ip_address(addr) in net for addr in addresses for net in networks),
            "origem administrativa ou IP da VPS pertence ao proxy; prova direta ausente")
    result=sorted(set([str(origin),*addresses,*ranges]))
    validate([],result)
    return result
