"""Draft projection for the existing dedicated alias daemon; no OS calls."""
import hashlib
from site_sftp_alias_startup import read_generation
from site_sftp_alias_assets import read_names
from site_sftp_mixed_inventory import site_for
from site_sftp_login_names import candidate_config
from site_sftp_external_projection import projected_config
from site_sftp_external_lease import active_marker
from site_sftp_external_transaction import digest, require

def project(files,selected,*,row,plan,guard,grants,release,protected,boot,now_ns,pending):
    """Caller must prove root marker ownership, committed generation and live guard.

    Canonical configuration and credential byte objects stay untouched.
    """
    selected=read_generation(selected)
    require(pending is None and selected["isolated"] and selected["records"],"geração SFTP em transição")
    require(plan["generation"]==digest(selected) and plan["release"]==release
            and plan["protected"]==protected,"baseline de partida mudou")
    active_marker(row,plan=plan,guard=guard,boot=boot,now_ns=now_ns)
    names=read_names(selected["names"],selected["records"])
    entries=[(site_for(r),r["method"]) for r in selected["records"]]
    require(files.get("sshd_config")== (candidate_config(entries,names).encode("ascii"),0o600),
            "configuração canônica da geração mudou")
    external=projected_config(entries,names,plan["endpoint"],grants)
    require(plan["scope"]==external["approval"],"escopo SFTP mudou")
    return ({**files,"sshd_config":(external["config"].encode("ascii"),0o600)},
            {"listen":plan["endpoint"]["listen"],"allow_users":external["allow_users"],
             "lease":digest(row),"config_sha256":hashlib.sha256(external["config"].encode("ascii")).hexdigest()})
