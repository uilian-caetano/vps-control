"""Root-only, fixed QA operation for a confirmed PAM/bootstrap/smoke.

The component worker already owns the install and panel maintenance locks.
Take the site-account lock once; never recur into a worker that reacquires
those locks. Only a real empty-inventory loopback test may authorize the
password option. No external listener is opened and no administrative SSH
configuration or Unix password is changed.
"""
import os
from pathlib import Path
from release_compatibility import APP,compatible_pair
from site_sftp_qa_smoke import qa_boundary
from site_dependency_maintenance import queue_idle
from site_publication_journal import JOB
from site_sftp_identity import STATE
from site_sftp_password_ready import READY,REPORTS,check,smoke_report,publish_empty_ready,approve_locked
from site_sftp_password_pam import install,package_proof
from site_sftp_mixed_lifecycle import Runtime
from site_sftp_mixed_store import read_registry
from site_sftp_lifecycle import histories
from site_hosting_transaction import require,directory
from provision_site_account import state_lock
from site_sftp_password_qa_smoke import execute
from site_dependency_maintenance import service_proof

MINIMUM=197


def preflight(job,*,confirm=False,snapshot_confirmed=False):
    require(confirm is True and snapshot_confirmed is True and os.geteuid()==0
            and isinstance(job,str) and JOB.fullmatch(job)
            and Path(__file__).resolve().parent==APP/'installer/debian',
            'homologacao exige autorizacao QA, snapshot e release instalada')
    qa_boundary(True);queue_idle(job);compatible_pair(MINIMUM)
    package_proof();histories(STATE)
    require(read_registry(STATE)==[],'homologacao exige acessos SFTP retirados')
    Runtime().verify([],{})
    if os.path.lexists(REPORTS):
        directory(REPORTS,private=True)
        require(len(list(REPORTS.iterdir()))<100,'historico de ensaios exige revisao')
        for prior in REPORTS.iterdir():
            require(JOB.fullmatch(prior.name),'historico de ensaio divergente')
            smoke_report(prior.name)
    if os.path.lexists(READY):require(check(),'aprovacao anterior exige revisao')
    return True


def verify_and_enable(job,*,confirm=False,snapshot_confirmed=False):
    # The caller (fixed component worker) holds the install/panel locks.
    preflight(job,confirm=confirm,snapshot_confirmed=snapshot_confirmed)
    account=state_lock()
    try:
        preflight(job,confirm=confirm,snapshot_confirmed=snapshot_confirmed)
        before=service_proof()
        if os.path.lexists(READY):
            # No fixture creation or credential change on an already-proved gate.
            require(check() and publish_empty_ready(),'metadata de SFTP divergente')
        else:
            install(confirm=True)
            require(execute(True,report_id=job,own_job=job,already_locked=True)==job,
                    'ensaio SFTP nao concluido')
            require(service_proof()==before,'servicos ou listeners alterados no ensaio')
            require(approve_locked(job,confirm=True,own_job=job),'aprovacao do ensaio divergente')
        require(service_proof()==before,'servicos ou listeners alterados')
        return {'status':'done','password_ready':True}
    finally:os.close(account)
