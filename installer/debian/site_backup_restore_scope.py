"""Exact same-mounted-filesystem scope exchange, no fallback rename.

Caller must prove the reserved site/UID, scoped restore unit, maintenance
locks and absence of nested mounts. The original directory is retained in
the root-private candidate. A mismatch is never retried automatically.
"""
import ctypes,errno,os,stat
from site_hosting_transaction import require
SCOPES=frozenset(("public","data","app"))
EXCHANGE=2

def directory_identity(fd,name):
    require(name in SCOPES,"escopo inválido")
    info=os.stat(name,dir_fd=fd,follow_symlinks=False)
    require(stat.S_ISDIR(info.st_mode),"escopo não é diretório")
    return [info.st_dev,info.st_ino]

def exchange(live_fd,candidate_fd,name,expected):
    require(type(live_fd) is int and type(candidate_fd) is int and live_fd!=candidate_fd and name in SCOPES
            and type(expected) is dict and set(expected)=={"original","candidate"},"troca de escopo inválida")
    left=os.fstat(live_fd);right=os.fstat(candidate_fd)
    require(stat.S_ISDIR(left.st_mode) and stat.S_ISDIR(right.st_mode) and left.st_dev==right.st_dev
            and left.st_ino!=right.st_ino,"troca exige mesmo filesystem")
    require(directory_identity(live_fd,name)==expected["original"] and directory_identity(candidate_fd,name)==expected["candidate"]
            and expected["original"][0]==expected["candidate"][0] and expected["original"]!=expected["candidate"],
            "escopo mudou antes da troca")
    try:call=ctypes.CDLL(None,use_errno=True).renameat2
    except AttributeError:raise RuntimeError("renameat2 indisponível; nenhuma troca") from None
    call.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
    call.restype=ctypes.c_int
    raw=name.encode("ascii")
    if call(live_fd,raw,candidate_fd,raw,EXCHANGE)!=0:
        raise OSError(ctypes.get_errno(),"troca de escopo recusada")
    # Do not emulate an exchange with multiple non-atomic renames.
    os.fsync(live_fd);os.fsync(candidate_fd)
    require(directory_identity(live_fd,name)==expected["candidate"]
            and directory_identity(candidate_fd,name)==expected["original"],"troca inconclusiva exige revisão")
    return True
