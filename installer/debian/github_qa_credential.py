"""Root-only, dedicated ingress and token storage for QA artifact reads.

No token is shown, logged, passed as an argument or placed in Git. No token
replacement without a separate rotation workflow; no automatic permission grant.
"""
import argparse,json,os,stat,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cloudflare_ingress import read_key,openssl,decode_ciphertext
from github_qa_client import GithubQA,TOKEN
from site_hosting_transaction import create,require,sync_directory,directory

BASE=Path("/etc/vps-control-panel")
PRIVATE=BASE/"github-qa-ingress.key.pem"
PUBLIC=BASE/"github-qa-ingress.pub.pem"
SECRET=BASE/"github-qa-read.token"


def initialize():
    require(os.geteuid()==0,"root obrigatorio");directory(BASE)
    if os.path.lexists(PRIVATE) or os.path.lexists(PUBLIC):
        private=read_key(PRIVATE,0o600);public=read_key(PUBLIC,0o644)
        require(openssl("pkey","-pubout",input_data=private)==public,"par de chaves de ingresso divergente")
        return
    private=openssl("genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:3072")
    public=openssl("pkey","-pubout",input_data=private)
    require(private.startswith(b"-----BEGIN PRIVATE KEY-----") and public.startswith(b"-----BEGIN PUBLIC KEY-----"),"par de chaves invalido")
    create(PRIVATE,private,0o600)
    try:create(PUBLIC,public,0o644);sync_directory(BASE)
    except BaseException:
        if not os.path.lexists(PUBLIC) and read_key(PRIVATE,0o600)==private:PRIVATE.unlink();sync_directory(BASE)
        raise


def token_from_envelope(ciphertext):
    require(os.geteuid()==0,"root obrigatorio");read_key(PRIVATE,0o600)
    token=openssl("pkeyutl","-decrypt","-inkey",str(PRIVATE),"-pkeyopt","rsa_padding_mode:oaep",
                  input_data=decode_ciphertext(ciphertext)).decode("ascii")
    require(TOKEN.fullmatch(token) is not None,"token fine-grained invalido")
    return token


def save(ciphertext,*,confirm=False,client_type=GithubQA):
    require(confirm is True and os.geteuid()==0,"confirmacao root obrigatoria")
    directory(BASE);require(not os.path.lexists(SECRET),"credencial existente; rotacao separada obrigatoria")
    token=token_from_envelope(ciphertext)
    require(client_type(token).verify_access() is True,"permissao GitHub nao verificada")
    create(SECRET,(token+"\n").encode("ascii"),0o600);sync_directory(BASE)


def read_token():
    require(os.geteuid()==0,"root obrigatorio");directory(BASE)
    fd=os.open(SECRET,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd);require(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                                    and stat.S_IMODE(info.st_mode)==0o600 and 1<=info.st_size<=256,"credencial insegura")
        data=os.read(fd,257);require(len(data)==info.st_size,"credencial alterada")
        token=data.decode("ascii").removesuffix("\n");require(TOKEN.fullmatch(token) is not None,"credencial invalida")
        return token
    finally:os.close(fd)


def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=("initialize","configure-envelope","verify"));p.add_argument("--confirm",action="store_true");a=p.parse_args()
    try:
        require(a.confirm and os.geteuid()==0,"confirmacao root obrigatoria")
        if a.action=="initialize":initialize()
        elif a.action=="configure-envelope":
            data=sys.stdin.buffer.read(1025);require(len(data)<=1024,"envelope excedente")
            request=json.loads(data);require(isinstance(request,dict) and set(request)=={"ciphertext"},"envelope invalido")
            save(request["ciphertext"],confirm=True)
        else:require(GithubQA(read_token()).verify_access(),"acesso nao confirmado")
        print("OK GitHub QA",flush=True)
    except (OSError,ValueError,RuntimeError,UnicodeError):sys.exit("FALHA: credencial GitHub QA recusada")


if __name__=="__main__":main()
