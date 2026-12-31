"""Explicit boot marker adapter used only by the dedicated alias daemon.

Without the private marker there is no external projection, command, listener
or change to the persistent configuration. No marker writer or activation CLI.
"""
from site_sftp_external_marker_io import read,verify_envelope,boot_digest,now_ns
from site_sftp_external_boundary import protection,stable_host
from site_sftp_external_startup import project
from site_sftp_external_transaction import require
from site_sftp_alias_runtime import release_identity
from site_sftp_alias_store import Store
from site_sftp_identity import STATE

def snapshot(selected):
    value=Store(STATE,lambda:False).read()
    require(type(value) is dict and value["pending"] is None and value["committed"]==selected,
            "geração externa não committed")
    return value

def prepare(files,selected):
    marker=read()
    if marker is None:return files,None
    snap=snapshot(selected);plan=marker["marker"]["plan"]
    guard=verify_envelope(marker,plan=plan)
    protected,host=protection(plan["endpoint"],selected)
    release=release_identity()
    body,proof=project(files,selected,row=marker["marker"],plan=plan,guard=guard,grants=marker["grants"],
                       release=release,protected=protected,boot=boot_digest(),now_ns=now_ns(),pending=snap["pending"])
    require(verify_envelope(marker,plan=plan)==guard and snapshot(selected)==snap and stable_host(plan["endpoint"])==host,
            "estado externo mudou antes da projeção")
    return body,{"marker":marker,"guard":guard,"host":host,"release":release,"proof":proof}

def recheck(context,selected):
    if context is None:
        require(read() is None,"lease apareceu durante a partida local")
        return True
    marker=context["marker"];plan=marker["marker"]["plan"]
    require(snapshot(selected)["pending"] is None and release_identity()==context["release"]
            and stable_host(plan["endpoint"])==context["host"]
            and verify_envelope(marker,plan=plan)==context["guard"],"lease mudou antes do listener")
    return True
