"""Pure SFTP-only plan for a separate OpenSSH daemon and per-site chroots.

No account creation, mount, service activation or firewall write. Existing
administrative SSH is never edited by this plan.
"""
import base64,binascii,ipaddress,re,struct
from site_specs import SiteSpec

KEY=re.compile(r"[A-Za-z0-9+/]+={0,2}\Z")
ROOT="/srv/vps-control/sftp"
KEYS="/etc/vps-control-sftp/keys"
HOSTKEY="/etc/vps-control-sftp/host_ed25519"


def public_key(value):
    """Accept only a canonical Ed25519 public key, never injected options."""
    if not isinstance(value,str) or not 40<=len(value)<=500 or any(c in value for c in "\r\n\t\x00"):
        raise ValueError("chave publica invalida")
    pieces=value.strip().split(" ");pieces=[p for p in pieces if p]
    if len(pieces)<2 or pieces[0]!="ssh-ed25519" or not KEY.fullmatch(pieces[1]):raise ValueError("somente chave Ed25519")
    try:raw=base64.b64decode(pieces[1],validate=True)
    except (ValueError,binascii.Error):raise ValueError("chave invalida") from None
    typ=b"ssh-ed25519"
    if len(raw)!=4+len(typ)+4+32 or raw[:4]!=struct.pack(">I",len(typ)) or raw[4:4+len(typ)]!=typ or raw[4+len(typ):8+len(typ)]!=struct.pack(">I",32):
        raise ValueError("formato de chave Ed25519 invalido")
    return "ssh-ed25519 "+base64.b64encode(raw).decode("ascii")+"\n"


def site_plan(site,key):
    if not isinstance(site,SiteSpec):raise ValueError("site invalido")
    return {"slug":site.slug,"user":site.user,"source":site.root,"chroot":ROOT+"/"+site.user,
            "mount":ROOT+"/"+site.user+"/public","authorized_keys":KEYS+"/"+site.user,"key":public_key(key)}


def daemon_config(sites,*,port=2222,listen="127.0.0.1"):
    if type(port) is not int or not 1024<=port<=65535 or port in {8443,18443} or not isinstance(sites,list) or not 1<=len(sites)<=100:
        raise ValueError("porta ou inventario SFTP invalido")
    address=ipaddress.ip_address(listen)
    # Tester only; a separate approved release is needed to expose externally.
    if not address.is_loopback:raise ValueError("listen publico requer homologacao e autorizacao")
    if any(not isinstance(site,SiteSpec) for site in sites):raise ValueError("site invalido")
    users=sorted(site.user for site in sites)
    if len(users)!=len(set(users)):raise ValueError("identidade duplicada")
    return (f"Port {port}\nListenAddress {address}\nHostKey {HOSTKEY}\nPidFile /run/vps-control-sftp/sshd.pid\n"
            "AddressFamily any\nPermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n"
            "PubkeyAuthentication yes\nAuthenticationMethods publickey\nPubkeyAcceptedAlgorithms ssh-ed25519\n"
            "StrictModes yes\nUsePAM yes\nPermitEmptyPasswords no\nPermitUserEnvironment no\nPermitUserRC no\n"
            "DisableForwarding yes\nAllowTcpForwarding no\nAllowAgentForwarding no\nX11Forwarding no\nPermitTunnel no\nPermitTTY no\n"
            "MaxAuthTries 3\nMaxSessions 1\nLoginGraceTime 30\nMaxStartups 3:30:10\nLogLevel VERBOSE\n"
            f"AllowUsers {' '.join(users)}\nAuthorizedKeysFile {KEYS}/%u\nChrootDirectory {ROOT}/%u\n"
            "Subsystem sftp internal-sftp\nForceCommand internal-sftp -d /public -u 0022 -P symlink,hardlink\n")


def mount_unit(site):
    """Canonical persistent systemd bind unit for one public tree.

    All path components consist of validated ASCII slugs and fixed roots.
    systemd path escaping converts literal hyphens to \x2d before joining.
    The root adapter must independently check the name with systemd-escape.
    """
    if not isinstance(site,SiteSpec):raise ValueError("site invalido")
    source=site.root;target=ROOT+"/"+site.user+"/public"
    name="-".join(part.replace("-",r"\x2d") for part in target.split("/") if part)+".mount"
    return name,("[Unit]\nDescription=VPS Control SFTP public site mount\nBefore=vps-control-sftp.service\n"
                 f"[Mount]\nWhat={source}\nWhere={target}\nType=none\nOptions=bind,rw,nodev,nosuid,noexec\n"
                 "[Install]\nWantedBy=multi-user.target\n")
