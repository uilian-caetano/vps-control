"""Process-local budget for optional database operations in the 210s worker.

No cancellation of an already-started transaction by replay. Bound individual
subprocesses and stop before the next mutation; leave explicit recovery time.
Kernel/filesystem stalls remain a fail-closed service timeout and need review.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import time
from site_hosting_transaction import require

LIMIT=ContextVar("mariadb-operation-limit",default=None)
@contextmanager
def budget(*,clock=time.monotonic,operation=125,recovery=65):
    require(callable(clock) and type(operation) is int and type(recovery) is int
            and 0<operation<=125 and 0<recovery<=65,"prazo MariaDB inválido")
    require(LIMIT.get() is None,"prazo MariaDB já configurado")
    start=clock();token=LIMIT.set((clock,start+operation,start+operation+recovery))
    try:yield
    finally:LIMIT.reset(token)

def timeout(seconds):
    require(type(seconds) in (int,float) and seconds>0,"prazo de comando MariaDB inválido")
    value=LIMIT.get()
    if value is None:return seconds
    clock,deadline,_=value;remaining=deadline-clock()
    require(remaining>0.25,"prazo de operação MariaDB excedido")
    return min(seconds,remaining)

def guard():
    timeout(1);return True

def begin_rollback():
    value=LIMIT.get()
    if value is not None:
        clock,_,recovery=value
        LIMIT.set((clock,recovery,recovery))
    guard()
