"""Prepare and reverse site configuration in an isolated staging tree.

This module never reloads services, creates users, or writes to the live root.
"""

import hashlib
import json
import os
from pathlib import Path
import stat

from site_specs import SiteSpec


class StageError(RuntimeError):
    pass


def _safe_directory(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise StageError("diretório de staging inseguro")
    if os.name == "posix" and stat.S_IMODE(path.stat().st_mode) & 0o022:
        raise StageError("diretório de staging gravável por terceiros")


def _layout(site: SiteSpec) -> dict[str, bytes]:
    name = "vps-site-" + site.slug
    return {
        f"etc/nginx/sites-available/{name}.conf": site.nginx_http().encode(),
        f"etc/php/8.4/fpm/pool.d/{name}.conf": site.fpm_pool().encode(),
        f"srv/vps-control/sites/{site.slug}/public/index.php":
            b"<?php\ndeclare(strict_types=1);\necho 'site ready';\n",
    }


def _manifest(base: Path, slug: str) -> Path:
    return base / "var/lib/vps-control-sites" / (slug + ".json")


def _ensure_parent(base: Path, target: Path, created: list[Path]) -> None:
    parent = base
    for component in target.relative_to(base).parts[:-1]:
        parent = parent / component
        if parent.exists() or parent.is_symlink():
            _safe_directory(parent)
        else:
            parent.mkdir(mode=0o700)
            created.append(parent)


def _read_manifest(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise StageError("manifesto ausente ou inseguro")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"slug", "domain", "files"}:
        raise StageError("manifesto inválido")
    return data


def stage(base: Path, site: SiteSpec) -> dict:
    """Create only absent files, then atomically publish a manifest."""
    base = Path(base)
    _safe_directory(base)
    if not isinstance(site, SiteSpec):
        raise StageError("site inválido")
    files = _layout(site)
    manifest = _manifest(base, site.slug)
    state = manifest.parent
    if state.exists():
        _safe_directory(state)
        for other in state.glob("*.json"):
            record = _read_manifest(other)
            if record["slug"] == site.slug or record["domain"] == site.domain:
                raise StageError("site ou domínio já cadastrado")
    for relative in files:
        target = base / relative
        if target.exists() or target.is_symlink():
            raise StageError("destino de staging ocupado")
    created = []
    try:
        for relative, content in files.items():
            target = base / relative
            _ensure_parent(base, target, created)
            with target.open("xb") as output:
                output.write(content)
            target.chmod(0o600)
            created.append(target)
        _ensure_parent(base, manifest, created)
        record = {"slug": site.slug, "domain": site.domain,
                  "files": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}}
        with manifest.open("x", encoding="utf-8") as output:
            created.append(manifest)
            json.dump(record, output, sort_keys=True)
            output.write("\n")
        manifest.chmod(0o600)
        return record
    except BaseException:
        for path in reversed(created):
            if path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    pass
            else:
                path.unlink(missing_ok=True)
        raise


def unstage(base: Path, slug: str) -> None:
    """Remove a staged site only if every file still matches its manifest."""
    base = Path(base)
    _safe_directory(base)
    if not isinstance(slug, str):
        raise StageError("identificador inválido")
    try:
        SiteSpec(slug, "demo.test", local=True)
    except ValueError as error:
        raise StageError("identificador inválido") from error
    manifest = _manifest(base, slug)
    record = _read_manifest(manifest)
    if record["slug"] != slug or not isinstance(record["files"], dict):
        raise StageError("manifesto divergente")
    expected = _layout(SiteSpec(slug, record["domain"], local=True))
    if set(record["files"]) != set(expected):
        raise StageError("lista de arquivos divergente")
    paths = []
    for name, digest in record["files"].items():
        path = base / name
        if (path.is_symlink() or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise StageError("arquivo alterado; reversão recusada")
        paths.append(path)
    for path in paths:
        path.unlink()
    manifest.unlink()
    for path in paths:
        parent = path.parent
        while parent != base:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    try:
        manifest.parent.rmdir()
    except OSError:
        pass
