"""Journalled activation of an exclusive administrative reverse proxy.

This library is inert and performs no commands itself. The root adapter
verifies the operator inventory, live port and certificate lineage and
holds the global panel maintenance lock before calling it.
"""
import os
from pathlib import Path
from site_hosting_transaction import (TransactionError, require, directory, parents,
                                      lock, create, check_file, check_link,
                                      digest, journal, sync_directory)
from site_hosting_tls_transaction import read_record, replace_checked


def activate(candidate, *, base, state, preflight, prepare_challenge,
             syntax, reload_nginx, probe_http, certificate_exists, issue,
             verify_certificate, probe_https, probe_previous):
    base,state=Path(base),Path(state)
    directory(state, private=True)
    name="vps-control-public-panel.conf"
    require(candidate["nginx_file"]=="etc/nginx/sites-available/"+name,"destino administrativo invalido")
    config=base/candidate["nginx_file"]
    enabled=base/"etc/nginx/sites-enabled"/name
    for path in (config,enabled):
        parents(base,path)
    challenge,full=(candidate[key].encode("ascii") for key in ("challenge","config"))
    record_path=state/"panel.json"
    record={"domain":candidate["domain"],"port":candidate["port"],"addresses":candidate["addresses"],
            "webroot":candidate["webroot"],"lineage":candidate["lineage"],
            "config_sha256":digest(full),"challenge_sha256":digest(challenge),
            "status":"preparing"}
    with lock(state):
        if os.path.lexists(record_path):
            require(read_record(record_path)=={**record,"status":"active"},"operacao anterior exige revisao")
            check_file(config,full);check_link(enabled,config)
            preflight(candidate,"active")
            verify_certificate(candidate);probe_https(candidate)
            return "already_active"
        preflight(candidate,"new")
        require(not os.path.lexists(config) and not os.path.lexists(enabled),"destino ocupado; nenhuma alteracao")
        journal(record_path,record,initial=True)
        created_config=created_link=reload_attempted=False
        current=challenge
        try:
            prepare_challenge(candidate)
            create(config,challenge,0o644);created_config=True
            sync_directory(config.parent)
            os.symlink(str(config),enabled);created_link=True
            sync_directory(enabled.parent)
            syntax()
            reload_attempted=True
            reload_nginx()
            probe_http(candidate)
            preflight(candidate,"challenge")
            if not certificate_exists(candidate):
                issue(candidate)
            verify_certificate(candidate)
            preflight(candidate,"challenge")
            replace_checked(config,challenge,full)
            current=full
            syntax();reload_nginx()
            probe_https(candidate)
            check_file(config,full);check_link(enabled,config)
            journal(record_path,{**record,"status":"active"})
            return "activated"
        except BaseException as error:
            try:
                if created_config: check_file(config,current)
                elif os.path.lexists(config): raise TransactionError("configuracao externa")
                if created_link: check_link(enabled,config)
                elif os.path.lexists(enabled): raise TransactionError("vinculo externo")
                if created_link: enabled.unlink();sync_directory(enabled.parent)
                if created_config: config.unlink();sync_directory(config.parent)
                syntax()
                if reload_attempted:
                    reload_nginx();probe_previous()
                journal(record_path,{**record,"status":"rolled_back"})
            except BaseException as rollback_error:
                journal(record_path,{**record,"status":"review"})
                raise TransactionError("ativacao e rollback falharam; revisao necessaria") from rollback_error
            raise TransactionError("ativacao recusada; configuracao restaurada; certificado preservado") from error
