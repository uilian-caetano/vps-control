"""Definitions and permissions for site service identities on Debian 13."""

from dataclasses import dataclass

from site_specs import SiteSpec


@dataclass(frozen=True)
class DirectorySpec:
    path: str
    owner: str
    group: str
    mode: int


def sysusers_line(site: SiteSpec) -> str:
    if not isinstance(site, SiteSpec):
        raise ValueError("site inválido")
    return (f'u {site.user} - "VPS Control site {site.slug}" '
            '/nonexistent /usr/sbin/nologin\n')


def directories(site: SiteSpec) -> tuple[DirectorySpec, ...]:
    if not isinstance(site, SiteSpec):
        raise ValueError("site inválido")
    base = f"/srv/vps-control/sites/{site.slug}"
    return (
        DirectorySpec("/srv/vps-control", "root", "root", 0o755),
        DirectorySpec("/srv/vps-control/sites", "root", "root", 0o711),
        DirectorySpec(base, site.user, "www-data", 0o750),
        DirectorySpec(base + "/public", site.user, "www-data", 0o750),
    )
