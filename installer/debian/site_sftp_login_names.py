"""Pure candidate login allocation; never alters NSS, PAM or sshd.

A friendly login is not a second host account. An eventual isolated daemon
must resolve exactly one name per UID, retain the canonical UID/GID and use
explicit canonical paths. Until that boundary is proven, do not expose this
proposal as an operational username.
"""
import re
from collections import Counter
from site_specs import SiteSpec

SAFE = re.compile(r"[a-z][a-z0-9-]{0,30}[a-z0-9]\Z|[a-z]\Z")
RESERVED = {"root", "admin", "administrator", "sshd", "nobody", "www-data", "daemon", "system", "ftp", "sftp", "backup", "operator", "postmaster", "mail", "sudo", "cdns"}

def require(value, message):
    if not value:
        raise ValueError(message)

def allowed(name):
    return isinstance(name, str) and SAFE.fullmatch(name) is not None and name not in RESERVED and not name.startswith(("vps-", "systemd-", "cdns-"))

def proposal(site):
    require(isinstance(site, SiteSpec), "site inválido")
    prefix = site.domain.split(".", 1)[0]
    return prefix if allowed(prefix) else site.user

def allocate(sites, host_names, previous=None):
    """Allocate stable noncolliding names from already-proven identities.

    `sites` comprises every eligible site generation, even when SFTP disabled;
    `host_names` must be a complete authoritative NSS snapshot (including all
    canonical site names). No lookup is performed in this pure function.
    Previous aliases are exact generation-bound tuples, not just slugs, and
    no existing login is silently renamed if a host account appears later.
    """
    require(type(sites) is list and len(sites) <= 100, "inventário inválido")
    require(type(host_names) is set and len(host_names) <= 65536 and all(type(x) is str and x and ":" not in x and "\n" not in x and "\0" not in x for x in host_names), "inventário NSS inválido")
    require(previous is None or type(previous) is dict, "projeção anterior inválida")
    previous = {} if previous is None else previous
    by_slug = {}
    uids, gids, domains, canonical = set(), set(), set(), set()
    for item in sites:
        require(type(item) is tuple and len(item) == 3, "identidade inválida")
        site, uid, gid = item
        require(isinstance(site, SiteSpec) and type(uid) is int and type(gid) is int and 100 <= uid <= 2147483647 and 100 <= gid <= 2147483647, "identidade inválida")
        require(site.slug not in by_slug and site.domain not in domains and uid not in uids and gid not in gids and site.user not in canonical and site.user in host_names, "identidade duplicada ou ausente")
        by_slug[site.slug] = item
        uids.add(uid); gids.add(gid); domains.add(site.domain); canonical.add(site.user)
    require(set(previous) <= set(by_slug), "geração anterior ausente; revogar antes")
    pinned = {}
    used = set()
    for slug, item in previous.items():
        site, uid, gid = by_slug[slug]
        require(type(item) is tuple and len(item) == 4 and item[:3] == (site.domain, uid, gid), "geração anterior mudou")
        name = item[3]
        require(name == site.user or (name == proposal(site) and allowed(name) and name not in host_names), "login anterior mudou ou conflita com NSS")
        require(name not in used, "login anterior duplicado")
        pinned[slug] = name; used.add(name)
    candidates = Counter(proposal(site) for site, _, _ in sites)
    result = {}
    for slug, (site, uid, gid) in sorted(by_slug.items()):
        name = pinned.get(slug)
        if name is None:
            candidate = proposal(site)
            # Collision between new name proposals: keep both existing
            # canonical identities. A previously issued alias stays stable.
            name = candidate if candidate not in host_names and candidate not in used and candidates[candidate] == 1 else site.user
            require(name not in used, "login canônico conflita")
            used.add(name)
        result[slug] = (site.domain, uid, gid, name)
    return result

def candidate_config(entries, names, *, port=2222):
    """Render an isolated namespace-only candidate, no host activation."""
    from site_sftp_auth_policy import choices, PAM_SERVICE
    from site_sftp_plan import daemon_config, ROOT, KEYS
    users = choices(entries)
    require(type(names) is dict and set(names) == {site.slug for site, _ in users.values()}, "projeção incompleta")
    aliases = {}
    for site, method in users.values():
        row = names[site.slug]
        require(type(row) is tuple and len(row) == 4 and row[0] == site.domain
                and type(row[1]) is int and type(row[2]) is int and 100 <= min(row[1], row[2]) <= max(row[1], row[2]) <= 2147483647,
                "identidade de login divergente")
        name = row[3]
        require(name in {site.user, proposal(site)} and name not in aliases, "login divergente")
        aliases[name] = (site, method)
    require(len({row[1] for row in names.values()}) == len(names) and len({row[2] for row in names.values()}) == len(names), "identidade duplicada")
    sites = [site for site, _ in users.values()]
    base = daemon_config(sites, port=port)
    changes = {"AllowUsers "+" ".join(sorted(users)):"AllowUsers "+" ".join(sorted(aliases)),
               "AuthorizedKeysFile "+KEYS+"/%u":"AuthorizedKeysFile none",
               "ChrootDirectory "+ROOT+"/%u":"ChrootDirectory none"}
    lines = base.splitlines()
    for old, new in changes.items():
        require(lines.count(old) == 1, "configuração canônica mudou")
        lines[lines.index(old)] = new
    if any(method == "password" for _, method in aliases.values()):
        lines += ["PerSourceMaxStartups 3", "PerSourcePenalties authfail:5s min:15s max:120s"]
    for name,(site,method) in sorted(aliases.items()):
        lines += ["Match User "+name, "    ChrootDirectory "+ROOT+"/"+site.user,
                  "    AuthorizedKeysFile "+KEYS+"/"+site.user]
        if method == "password":
            lines += ["    PasswordAuthentication yes", "    PubkeyAuthentication no",
                      "    KbdInteractiveAuthentication no", "    AuthenticationMethods password",
                      "    PAMServiceName "+PAM_SERVICE, "    PermitEmptyPasswords no"]
    return "\n".join(lines)+"\n"
