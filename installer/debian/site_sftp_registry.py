"""Canonical SFTP inventory and daemon unit, independent of live mutations.

Only a root adapter with a verified site-account manifest and lifecycle lock
may persist a record or activate the rendered configuration.
"""
import base64
import hashlib
from site_specs import SiteSpec
from site_sftp_plan import public_key, daemon_config, mount_unit

SERVICE = "vps-control-sftp.service"
CONFIG = "/etc/vps-control-sftp/sshd_config"
FIELDS = {"slug", "domain", "local", "user", "uid", "gid", "key", "fingerprint"}


def fingerprint(key):
    raw = base64.b64decode(public_key(key).split()[1], validate=True)
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode("ascii").rstrip("=")


def entry(site, uid, gid, key):
    if not isinstance(site, SiteSpec) or type(site.local) is not bool or type(uid) is not int or type(gid) is not int or not (100 <= uid <= 2147483647 and 100 <= gid <= 2147483647):
        raise ValueError("identidade de site invalida")
    return {"slug": site.slug, "domain": site.domain, "local": site.local, "user": site.user,
            "uid": uid, "gid": gid, "key": public_key(key).rstrip("\n"), "fingerprint": fingerprint(key)}


def validate(records):
    if not isinstance(records, list) or len(records) > 100:
        raise ValueError("inventario SFTP invalido")
    for record in records:
        if not isinstance(record, dict) or set(record) != FIELDS or type(record["local"]) is not bool:
            raise ValueError("registro SFTP invalido")
        site = SiteSpec(record["slug"], record["domain"], local=record["local"])
        if record != entry(site, record["uid"], record["gid"], record["key"]):
            raise ValueError("registro divergente")
    for field in ("slug", "user", "uid", "gid", "domain", "fingerprint"):
        if len({record[field] for record in records}) != len(records):
            raise ValueError("identidade/chave SFTP duplicada")
    return sorted(records, key=lambda record: record["slug"])


def change(records, site, uid, gid, key=None):
    """Replace/revoke one exact existing identity, never another site's key."""
    records = validate(records)
    if not isinstance(site, SiteSpec):
        raise ValueError("site invalido")
    existing = next((r for r in records if r["slug"] == site.slug), None)
    if existing and (existing["user"], existing["domain"], existing["local"], existing["uid"], existing["gid"]) != (site.user, site.domain, site.local, uid, gid):
        raise ValueError("identidade mudou; revisao necessaria")
    result = [r for r in records if r["slug"] != site.slug]
    if key is not None:
        result.append(entry(site, uid, gid, key))
    return validate(result)


def unit_for(sites):
    """Shared canonical unit; identical to legacy key-only projection."""
    units=sorted(mount_unit(site)[0] for site in sites)
    if not units:raise ValueError("inventario SFTP vazio")
    deps=" ".join(units)
    return ("[Unit]\nDescription=VPS Control isolated SFTP (QA loopback)\n"
            f"BindsTo={deps}\nAfter={deps}\n"
            "[Service]\nType=simple\nUMask=0077\nRuntimeDirectory=vps-control-sftp\nRuntimeDirectoryMode=0755\n"
            f"ExecStartPre=/usr/sbin/sshd -t -f {CONFIG}\n"
            f"ExecStart=/usr/sbin/sshd -D -e -f {CONFIG}\n"
            "ExecReload=/bin/kill -HUP $MAINPID\nRestart=on-failure\nRestartSec=5s\n"
            "[Install]\nWantedBy=multi-user.target\n")


def render(records):
    """Empty inventory means stopped daemon, not an unrestricted sshd."""
    records = validate(records)
    if not records:
        return None
    sites = [SiteSpec(r["slug"], r["domain"], local=r["local"]) for r in records]
    return {"config": daemon_config(sites), "unit": unit_for(sites),
            "keys": {r["user"]: r["key"] + "\n" for r in records},
            "mounts": dict(mount_unit(site) for site in sites)}
