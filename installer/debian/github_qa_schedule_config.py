"""Confirmed QA schedule change; an interruption cannot permit a surprise deploy."""
import os,time
from pathlib import Path
from github_qa_auto import configure
from github_qa_schedule import validate
from github_qa_auto_runtime import (read,read_schedule,save,marker,add_marker,
    remove_marker,metadata,SCHEDULE_NAME,ENABLE_NAME,RUNNING_NAME)
from site_hosting_transaction import require


def change_schedule(state,schedule,publish,preflight,*,confirm=False,now=None):
    """The worker holds the QA queue and panel release lock throughout."""
    require(confirm is True,'confirmacao obrigatoria')
    schedule=validate(schedule)
    state=Path(state);now=int(time.time()) if now is None else now
    prior=read(state);flag=state/ENABLE_NAME;running=state/RUNNING_NAME
    require(prior['status'] in ('disabled','waiting') and not marker(running),'operacao automatica em curso ou revisao')
    enabled=prior['enabled']
    require(marker(flag)==enabled,'marcador automatico divergente')
    old_schedule=read_schedule(state)
    # Check the exact active/rollback pair and other review boundaries before
    # mutating any state. A disabled schedule does not enable auto-install.
    preflight()
    if old_schedule==schedule:return prior
    disabled=configure(prior,False,now)
    desired=configure(disabled,enabled,now,schedule=schedule)
    remove_marker(flag)
    save(state,disabled,publish)
    path=state/SCHEDULE_NAME
    if os.path.lexists(path):metadata(path,0o640)
    publish(path,schedule)
    require(read_schedule(state)==schedule,'agenda automatica divergente')
    if enabled:
        save(state,desired,publish)
        try:add_marker(flag)
        except BaseException:
            # A marker-add failure always leaves the automatic mode disabled.
            remove_marker(flag);save(state,disabled,publish);raise
    return desired
