"""Dedicated encrypted SFTP-password-hash ingress (not enabled yet).

Ciphertext contains only a bcrypt hash, exact site identity and purpose.
The browser never queues plaintext; the root adapter does not print hashes.
The ingress key is separate from Cloudflare and GitHub. No mutation of PAM,
sshd, site accounts or Linux shadow occurs in this module.
"""
import json,os,re
from pathlib import Path
from cloudflare_ingress import read_key,openssl,decode_ciphertext
from site_hosting_transaction import create,require,sync_directory,directory
from site_sftp_auth_policy import password_hash
from site_specs import _SLUG

BASE=Path("/etc/vps-control-panel")
PRIVATE=BASE/"sftp-password-ingress.key.pem"
PUBLIC=BASE/"sftp-password-ingress.pub.pem"
PURPOSE="sftp-password-v1"


def initialize(*,confirm=False):
    require(confirm is True and os.geteuid()==0,"confirmacao root obrigatoria")
    directory(BASE)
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


def no_duplicates(items):
    out={}
    for key,value in items:
        require(key not in out,"envelope invalido");out[key]=value
    return out


def payload(raw,slug,fingerprint):
    require(isinstance(raw,bytes) and 0<len(raw)<=342 and isinstance(slug,str) and _SLUG.fullmatch(slug)
            and isinstance(fingerprint,str) and re.fullmatch("[a-f0-9]{64}",fingerprint),"envelope invalido")
    try:value=json.loads(raw.decode("ascii"),object_pairs_hook=no_duplicates)
    except (ValueError,UnicodeError):raise ValueError("envelope SFTP invalido") from None
    require(isinstance(value,dict) and set(value)=={"purpose","slug","fingerprint","hash"}
            and value["purpose"]==PURPOSE and value["slug"]==slug and value["fingerprint"]==fingerprint,
            "envelope nao corresponde ao site")
    return password_hash(value["hash"])


def decrypt(ciphertext,slug,fingerprint):
    require(os.geteuid()==0,"root obrigatorio");read_key(PRIVATE,0o600)
    raw=openssl("pkeyutl","-decrypt","-inkey",str(PRIVATE),"-pkeyopt","rsa_padding_mode:oaep",
                input_data=decode_ciphertext(ciphertext))
    return payload(raw,slug,fingerprint)
