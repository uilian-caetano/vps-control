"""Guarded QA certificate transaction; no CLI, Certbot or service commands.

The privileged QA adapter must independently verify inventory, DNS, ownership,
and its exact paths in ``preflight``. Hooks deliberately receive no shell text.
This module operates only on the paths explicitly supplied by that adapter.
"""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import secrets
import stat

from site_acme_certificate import validate as validate_certificate
from site_acme_release import plan
from site_specs import SiteSpec


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _regular(path: Path, *, private: bool = False) -> bytes:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024 * 1024 or
            (private and stat.S_IMODE(info.st_mode) & 0o077)):
        raise ValueError('arquivo divergente: ' + str(path))
    return path.read_bytes()


def _directory(path: Path, *, private: bool = True) -> None:
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o022 or
            (private and stat.S_IMODE(info.st_mode) & 0o077)):
        raise ValueError('diretório privado divergente: ' + str(path))


def _create(path: Path, data: bytes, mode: int) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb', closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(fd)


def _replace(path: Path, data: bytes, mode: int) -> None:
    temporary = path.parent / ('.' + path.name + '.' + secrets.token_hex(12))
    _create(temporary, data, mode)
    try:
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


@contextmanager
def _locked(path: Path):
    import fcntl  # Debian 13 only
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError('trava insegura')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def _nginx(site: SiteSpec, cert: Path, key: Path) -> bytes:
    http = site.nginx_http()
    if 'listen 127.0.0.1:8080;' not in http:
        raise ValueError('modelo HTTP divergente')
    https = http.replace('listen 127.0.0.1:8080;', 'listen 443 ssl;\n    listen [::]:443 ssl;', 1)
    https = https.replace('    server_name ',
                          f'    ssl_certificate {cert};\n    ssl_certificate_key {key};\n'
                          '    ssl_protocols TLSv1.2 TLSv1.3;\n    server_name ', 1)
    return https.encode('ascii')


def release(site: SiteSpec, *, cert: Path, chain: Path, key: Path, trust: Path,
            config: Path, releases: Path, backups: Path, lock: Path,
            expected_config_sha256: str, preflight, nginx_test, reload, probe, probe_previous,
            validator=validate_certificate) -> str:
    """Install or renew from staged files, restoring the old config on failure.

    All callback failures abort. ``probe`` must verify the new leaf fingerprint
    over HTTPS, and ``preflight`` must recheck approved inventory and DNS.
    Returns the release ID; backup remains for an explicit later rollback.
    """
    proposed = plan(site)
    if not isinstance(expected_config_sha256, str) or len(expected_config_sha256) != 64:
        raise ValueError('hash anterior obrigatório')
    _directory(config.parent, private=False)
    for directory in (releases, backups, lock.parent):
        _directory(directory)
    with _locked(lock):
        preflight(site)
        old = _regular(config)
        if stat.S_IMODE(config.lstat().st_mode) != 0o644:
            raise ValueError('modo da configuração ativa divergente')
        if _hash(old) != expected_config_sha256:
            raise ValueError('configuração ativa alterada')
        validator(site.domain, cert, chain, key, trust)
        generation = secrets.token_hex(12)
        destination = releases / generation
        backup = backups / generation
        destination.mkdir(mode=0o700)
        backup.mkdir(mode=0o700)
        _create(backup / 'nginx.conf', old, 0o600)
        _create(backup / 'nginx.sha256', expected_config_sha256.encode('ascii'), 0o600)
        _create(destination / 'cert.pem', _regular(cert), 0o600)
        _create(destination / 'chain.pem', _regular(chain), 0o600)
        _create(destination / 'key.pem', _regular(key, private=True), 0o600)
        # Revalidate the copied generation so a changed staging file cannot be used.
        checked = validator(site.domain, destination / 'cert.pem', destination / 'chain.pem',
                            destination / 'key.pem', trust)
        new = _nginx(site, destination / 'cert.pem', destination / 'key.pem')
        if proposed.domain != site.domain:
            raise ValueError('plano QA divergente')
        changed = False
        try:
            _replace(config, new, 0o644)
            changed = True
            nginx_test()
            reload()
            probe(site.domain, checked['certificate_sha256'])
        except Exception as error:
            if changed:
                try:
                    if _hash(_regular(config)) != _hash(new):
                        raise ValueError('configuração mudou durante a transação')
                    _replace(config, old, 0o644)
                    nginx_test()
                    reload()
                    probe_previous(site.domain)
                except Exception as rollback_error:
                    raise RuntimeError('falha na liberação e na restauração; backup preservado') from rollback_error
            raise RuntimeError('liberação recusada; configuração anterior restaurada') from error
        return generation


def rollback(site: SiteSpec, generation: str, *, config: Path, backups: Path, lock: Path,
             expected_active_sha256: str, preflight, nginx_test, reload, probe, probe_active) -> None:
    """Explicit rollback under the same per-site lock; preserves both generations."""
    plan(site)
    if not isinstance(generation, str) or len(generation) != 24 or any(c not in '0123456789abcdef' for c in generation):
        raise ValueError('geração inválida')
    _directory(config.parent, private=False)
    for directory in (backups, lock.parent):
        _directory(directory)
    with _locked(lock):
        preflight(site)
        active = _regular(config)
        if stat.S_IMODE(config.lstat().st_mode) != 0o644:
            raise ValueError('modo da configuração ativa divergente')
        if _hash(active) != expected_active_sha256:
            raise ValueError('configuração ativa alterada')
        backup = backups / generation
        _directory(backup)
        old = _regular(backup / 'nginx.conf', private=True)
        digest = _regular(backup / 'nginx.sha256', private=True).decode('ascii')
        if _hash(old) != digest:
            raise ValueError('backup divergente')
        try:
            _replace(config, old, 0o644)
            nginx_test()
            reload()
            probe(site.domain)
        except Exception as error:
            if _hash(_regular(config)) != _hash(old):
                raise RuntimeError('rollback recusado; configuração mudou') from error
            _replace(config, active, 0o644)
            nginx_test()
            reload()
            probe_active(site.domain)
            raise RuntimeError('rollback recusado; configuração ativa restaurada') from error
