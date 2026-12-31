"""Explicit dedicated PAM prerequisite; no package or SSH admin mutation."""
import argparse,hashlib,os,stat,subprocess,sys
from pathlib import Path
from site_hosting_transaction import require,directory,create,sync_directory,check_file
from site_sftp_auth_policy import PAM_SERVICE,pam_config
from site_sftp_password_ingress import initialize
from site_sftp_sshd import run as ssh_run,SSHD

PACKAGE="libpam-pwdfile"
PAM=Path("/etc/pam.d")
ADMIN_PAM=PAM/"sshd"
POLICY=PAM/PAM_SERVICE
ADMIN_CONFIG=Path("/etc/ssh/sshd_config")


def run(*args):
    return subprocess.run(args,check=True,timeout=20,capture_output=True,text=True,
                          env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}).stdout


def package_proof():
    require(run("/usr/bin/dpkg-query","-W","-f=${db:Status-Status}",PACKAGE).strip()=="installed",
            "componente PAM SFTP nao preparado")
    paths=[Path(line) for line in run("/usr/bin/dpkg-query","-L",PACKAGE).splitlines()
           if line.endswith("/security/pam_pwdfile.so")]
    require(len(paths)==1 and paths[0].is_absolute(),"modulo PAM divergente")
    resolved=paths[0].resolve(strict=True)
    require(resolved.name=="pam_pwdfile.so" and resolved.parent.name=="security"
            and resolved.is_relative_to(Path("/usr/lib")),"modulo PAM fora da biblioteca do sistema")
    for parent in resolved.parents:
        directory(parent)
    info=resolved.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and not info.st_mode&0o022 and 0<info.st_size<=1024*1024,"modulo PAM inseguro")
    require(not run("/usr/bin/dpkg","-V",PACKAGE).strip(),"integridade do pacote PAM divergente")
    return True


def admin_pam_bytes():
    directory(PAM)
    path=ADMIN_PAM
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and not info.st_mode&0o022 and 0<info.st_size<=32768,"PAM administrativo inseguro")
    return path.read_bytes()


def locked_account(user):
    # passwd -S exposes status only, never the Linux shadow hash.
    output=run("/usr/bin/passwd","-S",user).split()
    require(len(output)>=2 and output[:2]==[user,"L"],"senha Unix do site nao bloqueada")
    return True


def admin_snapshot(users):
    """Digest effective admin policy and prove dedicated password PAM unused.

    No admin config, service, or account is edited. Never keep output/secret
    in a journal or return it to the panel.
    """
    require(isinstance(users,list) and len(users)<=100 and len(set(users))==len(users),"usuarios invalidos")
    from site_specs import _SLUG
    h=hashlib.sha256(admin_pam_bytes())
    base=ssh_run(SSHD,"-T","-f",str(ADMIN_CONFIG)).stdout
    require("pamservicename sshd" in base.splitlines(),"PAM administrativo divergente")
    h.update(base.encode())
    for user in sorted(users):
        require(isinstance(user,str) and user.startswith("vps-site-") and _SLUG.fullmatch(user.removeprefix("vps-site-")),
                "usuario SFTP invalido")
        locked_account(user)
        effective=ssh_run(SSHD,"-T","-f",str(ADMIN_CONFIG),"-C",
                          "user="+user+",host=localhost,addr=127.0.0.1").stdout
        require("pamservicename sshd" in effective.splitlines(),"PAM administrativo divergente para conta do site")
        h.update(user.encode()+b"\0"+effective.encode())
    return h.hexdigest()


def verify_policy():
    require(os.geteuid()==0 and package_proof() is True,"PAM dedicado indisponivel")
    admin_pam_bytes()
    check_file(POLICY,pam_config().encode("ascii"))
    return True


def install(*,confirm=False):
    """Root-reviewed bootstrap after independent package installation."""
    require(confirm is True and os.geteuid()==0,"confirmacao root obrigatoria")
    package_proof();before=admin_snapshot([])
    directory(PAM)
    expected=pam_config().encode("ascii")
    if os.path.lexists(POLICY):check_file(POLICY,expected)
    else:
        create(POLICY,expected,0o644);os.chown(POLICY,0,0);sync_directory(PAM)
    verify_policy()
    initialize(confirm=True)
    require(admin_snapshot([])==before,"SSH administrativo alterado")
    return True


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--confirm",action="store_true");args=parser.parse_args()
    try:install(confirm=args.confirm);print("OK pre-requisitos SFTP senha; daemon e SSH administrativo preservados.")
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
        sys.exit("FALHA: pre-requisito PAM SFTP recusado; nenhuma senha ativada.")
