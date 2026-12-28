"""SQLite databases for one verified site, outside the public directory.
All database work happens after dropping root. No arbitrary filesystem paths or SQL writes.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time
from urllib.parse import quote

NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,47}")
MAX_BYTES = 64 * 1024 * 1024
MAX_ROWS = 100


def require(ok, message):
    if not ok:
        raise ValueError(message)


def private(path, create=False):
    if create:
        try:
            path.mkdir(mode=0o700)
        except FileExistsError:
            pass
    info=path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid()
            and stat.S_IMODE(info.st_mode)==0o700,"diretório privado divergente")
    return path


def filename(directory, name):
    require(isinstance(name,str) and NAME.fullmatch(name),"nome inválido")
    return directory/(name+".sqlite3")


def regular(path):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1
            and not info.st_mode & 0o077 and info.st_size<=MAX_BYTES,"banco inseguro ou grande")


def reserve(path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    os.close(fd)


def connection(path, mode="ro"):
    regular(path)
    db=sqlite3.connect("file:"+quote(str(path),safe="/")+"?mode="+mode,uri=True,timeout=3)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA cache_size=-1024")
        db.enable_load_extension(False)
        if mode=="ro":
            db.execute("PRAGMA query_only=ON")
        deadline=time.monotonic()+5
        db.set_progress_handler(lambda: int(time.monotonic()>deadline),1000)
        return db
    except BaseException:
        db.close()
        raise


def create(directory,name):
    path=filename(directory,name)
    reserve(path)
    try:
        with connection(path,"rw") as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("VACUUM")
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def listing(directory):
    rows=[]
    for path in directory.glob("*.sqlite3"):
        try:
            require(NAME.fullmatch(path.stem),"nome inválido")
            regular(path)
            rows.append({"name":path.stem,"bytes":path.stat().st_size})
        except (OSError,ValueError):
            continue
        require(len(rows)<=100,"limite de bancos excedido")
    return sorted(rows,key=lambda x:x["name"])


def tables(db):
    return [row[0] for row in db.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' AND length(name)<=128 ORDER BY name LIMIT 101")]


def rows(db,table,offset=0,limit=25):
    require(isinstance(table,str) and 0<len(table)<=128 and "\0" not in table,"tabela inválida")
    require(table in tables(db),"tabela desconhecida")
    require(type(offset) is int and 0<=offset<=100000 and type(limit) is int and 1<=limit<=MAX_ROWS,"paginação inválida")
    identifier='"'+table.replace('"','""')+'"'
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024*1024)
    cursor=db.execute(f"SELECT * FROM {identifier} LIMIT ? OFFSET ?",(limit,offset))
    columns=[x[0] for x in cursor.description]
    require(len(columns)<=128,"muitas colunas")
    result=[]
    for row in cursor:
        result.append([{"blob_bytes":len(v)} if isinstance(v,bytes) else (v[:2048] if isinstance(v,str) else v) for v in row])
    return {"columns":columns,"rows":result}


def copy_database(source,target):
    reserve(target)
    try:
        src=connection(source)
        try:
            dst=connection(target,"rw")
            try:
                page_count=src.execute("PRAGMA page_count").fetchone()[0]
                page_size=src.execute("PRAGMA page_size").fetchone()[0]
                require(page_count*page_size<=MAX_BYTES,"banco grande")
                deadline=time.monotonic()+15
                def progress(status,remaining,total):
                    require(time.monotonic()<deadline and total*page_size<=MAX_BYTES,"backup excedeu limite")
                src.backup(dst,pages=64,progress=progress,sleep=0.05)
                require(dst.execute("PRAGMA quick_check").fetchall()==[("ok",)],"cópia inválida")
            finally:
                dst.close()
        finally:
            src.close()
        regular(target)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def main():
    from site_specs import SiteSpec,_SLUG
    from provision_site_account import read_manifest,manifest_path,verify,state_lock
    parser=argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("action",choices=("list","create","tables","rows","backup","restore"))
    parser.add_argument("--name")
    parser.add_argument("--table")
    parser.add_argument("--offset",type=int,default=0)
    parser.add_argument("--limit",type=int,default=25)
    parser.add_argument("--backup")
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    require(os.geteuid()==0 and _SLUG.fullmatch(args.slug),"site inválido ou execução sem root")
    require(args.action in ("list","tables","rows") or args.confirm,"confirmação obrigatória")
    lock=state_lock()
    record=read_manifest(manifest_path(args.slug))
    site=SiteSpec(args.slug,record["domain"],local=record["domain"].endswith(".test"))
    verify(site,record)
    os.setgroups([])
    os.setgid(record["gid"])
    os.setuid(record["uid"])
    os.umask(0o077)
    base=Path(site.root).parent/"data"
    directory=private(base,create=args.action=="create")
    if args.action=="list":
        print(json.dumps(listing(directory),ensure_ascii=False))
    elif args.action=="create":
        create(directory,args.name)
    elif args.action in ("tables","rows"):
        db=connection(filename(directory,args.name))
        try:
            print(json.dumps(tables(db) if args.action=="tables" else rows(db,args.table,args.offset,args.limit),
                             ensure_ascii=False))
        finally:
            db.close()
    else:
        backups=private(directory/"backups",create=args.action=="backup")
        live=filename(directory,args.name)
        saved=filename(backups,args.backup)
        copy_database(live,saved) if args.action=="backup" else copy_database(saved,live)
    os.close(lock)


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    try:
        main()
    except (OSError,RuntimeError,ValueError,sqlite3.Error,KeyError):
        raise SystemExit("FALHA: operação SQLite recusada") from None
