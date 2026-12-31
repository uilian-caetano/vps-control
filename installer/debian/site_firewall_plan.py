"""Pure narrow web-IP block plan, not an executor.

No default-deny, no SSH/admin-panel changes, no existing tables flushed.
A future root adapter must verify the exact managed table, current source,
provider console recovery, and atomic rollback before any real rule change.
"""
import hashlib,ipaddress,json
TABLE='vps_control_guard'
WEB_PORTS=(80,443)
MAX_BLOCKS=256

def canonical(raw):
    if not isinstance(raw,str) or not 1<=len(raw)<=45 or raw!=raw.strip() or '%' in raw:
        raise ValueError('endereco IP invalido')
    try:ip=ipaddress.ip_address(raw)
    except ValueError:raise ValueError('informe um endereco IPv4 ou IPv6 individual') from None
    if not ip.is_global or ip.is_multicast or ip.is_loopback or (ip.version==6 and ip.ipv4_mapped is not None):
        raise ValueError('endereco nao elegivel para bloqueio publico')
    return ip

def validate(values,protected):
    if not isinstance(values,(tuple,list)) or len(values)>MAX_BLOCKS or not isinstance(protected,(tuple,list,set)):
        raise ValueError('lista de bloqueio invalida')
    ips=[canonical(x) for x in values]
    if len(ips)!=len(set(ips)):raise ValueError('IP duplicado')
    safe=set()
    for item in protected:
        try:
            if not isinstance(item,str) or item!=item.strip() or '%' in item:raise ValueError()
            # Only the trusted root adapter supplies protected IPs/CIDRs; this
            # never broadens the permitted address being blocked.
            network=ipaddress.ip_network(item,strict=True)
            safe.add(network)
        except (ValueError,TypeError):raise ValueError('origem administrativa nao comprovada') from None
    if not safe or any(ip in network for ip in ips for network in safe):raise ValueError('endereco protegido ou origem administrativa ausente')
    return tuple(str(v) for v in sorted(ips,key=lambda x:(x.version,int(x))))

def render(values,protected):
    ips=validate(values,protected)
    v4=[ip for ip in ips if ':' not in ip];v6=[ip for ip in ips if ':' in ip]
    lines=[f'table inet {TABLE} {{']
    for family,name,kind,items in (('ip','blocked4','ipv4_addr',v4),('ip6','blocked6','ipv6_addr',v6)):
        lines.append(f'  set {name} {{ type {kind};'+(' elements = { '+', '.join(items)+' };' if items else '')+' }')
    lines+=['  chain input {','    type filter hook input priority -5; policy accept;',
            '    ip saddr @blocked4 tcp dport { 80, 443 } counter drop',
            '    ip6 saddr @blocked6 tcp dport { 80, 443 } counter drop','  }','}']
    return '\n'.join(lines)+'\n'

def plan(current,action,address,protected):
    before=validate(current,protected);ip=str(canonical(address))
    if action=='block':
        if ip in before or len(before)>=MAX_BLOCKS:raise ValueError('IP ja bloqueado ou limite atingido')
        after=validate([*before,ip],protected)
    elif action=='unblock':
        if ip not in before:raise ValueError('IP nao pertence a lista gerenciada')
        after=validate([x for x in before if x!=ip],protected)
    else:raise ValueError('operacao de firewall invalida')
    value={'table':TABLE,'ports':list(WEB_PORTS),'action':action,'address':ip,'before':list(before),'after':list(after)}
    body=json.dumps(value,sort_keys=True,separators=(',',':')).encode('ascii')
    return {**value,'approval':hashlib.sha256(body).hexdigest(),'candidate':render(after,protected)}
