"""Journalled TLS transition, separate from the immutable HTTP journal.

Root adapter holds the panel maintenance lock; this library additionally
serializes managed hosting changes. No external commands are executed here.
"""
import json
import os
from pathlib import Path
import secrets
import stat

from site_hosting_transaction import (TransactionError, check_file, check_link,
                                      create, digest, directory, journal, lock,
                                      parents, require, sync_directory)


def read_record(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600
            and 0 < info.st_size <= 16384, "diario de hospedagem inseguro")
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict), "diario invalido")
    return value


def replace_checked(path, old, new):
    check_file(path, old)
    temporary = path.parent / ("." + path.name + "." + secrets.token_hex(12))
    create(temporary, new, 0o644)
    try:
        check_file(path, old)
        os.replace(temporary, path)
        sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def enable(candidate, *, base, state, preflight, prepare_challenge, syntax,
           reload_nginx, probe_http, issue, verify_certificate, probe_https):
    """Promote a canonical active HTTP host, or adopt an exact HTTPS host.

    Missing, interrupted or changed state fails closed; certificates issued
    before a rollback are preserved for review, never removed or re-issued
    automatically. Adoption does not perform ACME operations.
    """
    base, state = Path(base), Path(state)
    directory(state, private=True)
    slug = candidate["slug"]
    from site_specs import SiteSpec
    SiteSpec(slug, candidate["domains"][0])
    filename = "vps-site-" + slug + ".conf"
    require(candidate["nginx_file"] == "etc/nginx/sites-available/" + filename,
            "destino TLS divergente")
    config = base / candidate["nginx_file"]
    enabled = base / "etc/nginx/sites-enabled" / filename
    for path in (config, enabled):
        parents(base, path)
    old, challenge, https = (candidate[name].encode("ascii")
                             for name in ("original", "challenge_http", "https"))
    http_record = state / (slug + ".json")
    tls_record = state / ("tls-" + slug + ".json")
    backup = state / ("tls-" + slug + "-http.conf")
    record = {"slug": slug, "domains": candidate["domains"], "status": "preparing",
              "http_sha256": digest(old), "https_sha256": digest(https)}
    with lock(state):
        preflight(candidate)
        existing = read_record(http_record)
        require(existing.get("status") == "active" and existing.get("slug") == slug
                and existing.get("domains") == candidate["domains"]
                and existing.get("enabled") == str(enabled.relative_to(base))
                and existing.get("files", {}).get(candidate["nginx_file"]) == digest(old),
                "diario HTTP divergente")
        check_link(enabled, config)
        if os.path.lexists(tls_record):
            previous = read_record(tls_record)
            require(previous == {**record, "status": "active"}, "TLS anterior exige revisao")
            check_file(config, https)
            verify_certificate(candidate)
            probe_https(candidate)
            return "already_active"
        # Adoption is permitted only for the canonical configuration, after
        # the original HTTP journal and actual certificate are verified.
        try:
            check_file(config, https)
        except TransactionError:
            check_file(config, old)
        else:
            verify_certificate(candidate)
            probe_https(candidate)
            require(not os.path.lexists(backup), "backup TLS preexistente")
            create(backup, old, 0o600)
            journal(tls_record, {**record, "status": "active"}, initial=True)
            return "adopted"
        require(not os.path.lexists(backup), "backup TLS preexistente")
        create(backup, old, 0o600)
        journal(tls_record, record, initial=True)
        current = old
        try:
            prepare_challenge(candidate)
            replace_checked(config, current, challenge)
            current = challenge
            syntax()
            reload_nginx()
            probe_http(candidate)
            preflight(candidate)
            issue(candidate)
            verify_certificate(candidate)
            preflight(candidate)
            replace_checked(config, current, https)
            current = https
            syntax()
            reload_nginx()
            probe_https(candidate)
            check_file(config, https)
            check_link(enabled, config)
            journal(tls_record, {**record, "status": "active"})
            return "activated"
        except BaseException as error:
            try:
                check_file(config, current)
                check_link(enabled, config)
                if current != old:
                    replace_checked(config, current, old)
                    syntax()
                    reload_nginx()
                journal(tls_record, {**record, "status": "review"})
            except BaseException as rollback_error:
                journal(tls_record, {**record, "status": "review"})
                raise TransactionError("TLS e rollback falharam; revisao necessaria") from rollback_error
            raise TransactionError("TLS recusado; configuracao HTTP restaurada; revisar certificado") from error
