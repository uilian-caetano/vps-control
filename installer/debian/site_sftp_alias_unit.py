"""Exact generated unit for the dedicated private SFTP namespace."""
from site_sftp_registry import unit_for
from site_hosting_transaction import require

WRAPPER="/opt/vps-control-panel/installer/debian/site_sftp_alias_daemon.py"
COMMAND="/usr/bin/python3 -I -B "+WRAPPER
def isolated_unit(sites):
    text=unit_for(sites)
    old="ExecStart=/usr/sbin/sshd -D -e -f /etc/vps-control-sftp/sshd_config\n"
    reload="ExecReload=/bin/kill -HUP $MAINPID\n"
    require(text.count(old)==1 and text.count(reload)==1,"unidade canônica SFTP divergente")
    # No direct HUP: a new namespace must rebuild its verified material.
    # Existing service's canonical ExecStartPre continues to verify the
    # disk configuration; wrapper checks projected configuration again.
    return text.replace(old,"PrivateMounts=yes\nExecStart="+COMMAND+"\n",1).replace(reload,"",1)
