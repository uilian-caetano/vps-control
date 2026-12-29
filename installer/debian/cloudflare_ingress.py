"""Root-only encryption ingress; queued Cloudflare credentials stay ciphertext."""
import base64
import binascii
import os
from pathlib import Path
import re
import stat
import subprocess
from site_hosting_transaction import create,require,sync_directory

BASE=Path("/etc/vps-control-panel")
PRIVATE=BASE/"cloudflare-ingress.key.pem"
PUBLIC=BASE/"cloudflare-ingress.pub.pem"
OPENSSL="/usr/bin/openssl"


def read_key(path,mode):
    parent=path.parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid==0 and not parent.st_mode&0o022,"diretorio de chave inseguro")
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
            and stat.S_IMODE(info.st_mode)==mode and 0<info.st_size<=8192,"chave de ingresso insegura")
    return path.read_bytes()


def openssl(*args,input_data=None):
    result=subprocess.run([OPENSSL,*args],input=input_data,capture_output=True,timeout=20,check=False)
    if result.returncode!=0:raise ValueError("operacao criptografica recusada")
    return result.stdout


def initialize():
    require(os.geteuid()==0,"requer root")
    parent=BASE.lstat()
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid==0 and not parent.st_mode&0o022,"diretorio inseguro")
    if os.path.lexists(PRIVATE) or os.path.lexists(PUBLIC):
        private=read_key(PRIVATE,0o600);public=read_key(PUBLIC,0o644)
        require(openssl("pkey","-pubout",input_data=private)==public,"par de chaves divergente")
        return
    private=openssl("genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:3072")
    public=openssl("pkey","-pubout",input_data=private)
    require(private.startswith(b"-----BEGIN PRIVATE KEY-----") and public.startswith(b"-----BEGIN PUBLIC KEY-----"),
            "par de chaves invalido")
    create(PRIVATE,private,0o600)
    try:create(PUBLIC,public,0o644);sync_directory(BASE)
    except BaseException:
        if not os.path.lexists(PUBLIC) and read_key(PRIVATE,0o600)==private:
            PRIVATE.unlink();sync_directory(BASE)
        raise


def decode_ciphertext(value):
    if not isinstance(value,str) or len(value)!=512 or not re.fullmatch(r"[A-Za-z0-9+/]{512}",value):
        raise ValueError("envelope Cloudflare invalido")
    try:data=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):raise ValueError("envelope Cloudflare invalido") from None
    if len(data)!=384:raise ValueError("envelope Cloudflare invalido")
    return data


def decrypt(value):
    require(os.geteuid()==0,"requer root")
    read_key(PRIVATE,0o600)
    # OpenSSL uses OAEP's SHA-1 default, interoperable with PHP's OAEP
    # envelope. Only the ciphertext uses stdin, never the secret in argv.
    token=openssl("pkeyutl","-decrypt","-inkey",str(PRIVATE),"-pkeyopt","rsa_padding_mode:oaep",
                  input_data=decode_ciphertext(value)).decode("ascii")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,200}",token):raise ValueError("credencial invalida")
    return token


if __name__=="__main__":
    try:initialize();print("OK chave de ingresso Cloudflare")
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        raise SystemExit("FALHA: chave de ingresso exige revisao root.") from None
