"""Bounded projection of explicit managed Python unit journal messages."""
import json,os,selectors,subprocess,time
from pathlib import Path
from site_hosting_transaction import require
from site_specs import SiteSpec

RAW_LIMIT=2*1024*1024
OUTPUT_LIMIT=512*1024
MAX_ROWS=100

def render(raw,site,uid):
    require(isinstance(site,SiteSpec) and type(uid) is int and uid>0 and type(raw) is bytes and len(raw)<=RAW_LIMIT,
            "projeção de journal inválida")
    unit="vps-python-"+site.slug+".service"
    lines=raw.splitlines();require(len(lines)<=MAX_ROWS,"journal extenso")
    out=[]
    for line in lines:
        row=json.loads(line.decode("utf-8"))
        require(type(row) is dict and row.get("_SYSTEMD_UNIT")==unit and row.get("_UID")==str(uid),
                "mensagem fora da unidade/UID autorizado")
        message=row.get("MESSAGE")
        require(type(message) is str,"mensagem de journal não textual")
        # Keep newlines/tabs, replace other controls and cap individual entries.
        safe="".join(char if char in "\n\t" or ord(char)>=32 and ord(char)!=127 else "�" for char in message[:2048])
        timestamp=row.get("__REALTIME_TIMESTAMP","")
        require(type(timestamp) is str and timestamp.isdigit() and len(timestamp)<=18,"timestamp de journal inválido")
        out.append(timestamp+" "+safe+"\n")
    return "".join(out).encode("utf-8")[-OUTPUT_LIMIT:].decode("utf-8","ignore").encode("utf-8")

def bounded_read(args,*,timeout=6):
    with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C.UTF-8"}) as proc:
        output=bytearray();end=time.monotonic()+timeout
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while True:
                    left=end-time.monotonic();require(left>0 and sel.select(left),"journal indisponível")
                    chunk=os.read(proc.stdout.fileno(),65536)
                    if not chunk:break
                    output.extend(chunk);require(len(output)<=RAW_LIMIT,"journal excede limite")
            require(proc.wait(timeout=max(0.1,end-time.monotonic()))==0,"consulta de journal recusada")
            return bytes(output)
        finally:
            if proc.poll() is None:proc.kill();proc.wait()

def collect(target,uid,*,reader=bounded_read):
    from site_python_runtime import STATE,verify_live
    from site_hosting_tls_transaction import read_record
    require(target.runtime in {"python-wsgi","python-asgi"},"runtime não é Python")
    verify_live(target,read_record(STATE/(target.site.slug+".json")))
    unit="vps-python-"+target.site.slug+".service"
    raw=reader(["/usr/bin/journalctl","--no-pager","--quiet","--output=json",
                "--output-fields=MESSAGE,_SYSTEMD_UNIT,_UID,__REALTIME_TIMESTAMP","-n",str(MAX_ROWS),
                "_SYSTEMD_UNIT="+unit,"_UID="+str(uid)])
    return render(raw,target.site,uid)
