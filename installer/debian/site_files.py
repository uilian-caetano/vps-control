"""Read-only access to a single public tree under the site's unprivileged UID."""
import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import stat
import sys

LIMIT = 1024 * 1024
MAX_ENTRIES = 500
NAME = re.compile(r"[a-zA-Z0-9_][-a-zA-Z0-9_. ]{0,126}")


def parts(relative):
    if relative == "":
        return []
    names = relative.split("/")
    if len(names) > 12 or any(not NAME.fullmatch(x) or x.endswith((".", " ")) for x in names):
        raise ValueError("caminho inválido")
    return names


def validate(info, device, directory):
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    return (kind(info.st_mode) and info.st_uid == os.geteuid() and info.st_dev == device
            and not info.st_mode & 0o022 and (directory or info.st_nlink == 1))


@contextmanager
def opened(base, names, directory):
    with ExitStack() as stack:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(base, flags | os.O_DIRECTORY)
        stack.callback(os.close, fd)
        device = os.fstat(fd).st_dev
        if not validate(os.fstat(fd), device, True):
            raise PermissionError("raiz divergente")
        for index, name in enumerate(names):
            folder = directory or index < len(names) - 1
            before = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if not validate(before, device, folder):
                raise PermissionError("objeto não permitido")
            fd = os.open(name, flags | (os.O_DIRECTORY if folder else 0), dir_fd=fd)
            stack.callback(os.close, fd)
            after = os.fstat(fd)
            if before.st_ino != after.st_ino or not validate(after, device, folder):
                raise PermissionError("objeto alterado")
        yield fd


def listing(root, relative, query=""):
    if len(query) > 80:
        raise ValueError("pesquisa longa")
    rows = []
    with opened(root, parts(relative), True) as fd:
        device = os.fstat(fd).st_dev
        with os.scandir(fd) as entries:
            for index, entry in enumerate(entries):
                if index >= MAX_ENTRIES:
                    raise ValueError("limite de entradas excedido")
                if query.casefold() not in entry.name.casefold():
                    continue
                try:
                    parts(entry.name)
                    info = entry.stat(follow_symlinks=False)
                except (ValueError, FileNotFoundError):
                    continue
                folder = stat.S_ISDIR(info.st_mode)
                if validate(info, device, folder):
                    rows.append({"nome": entry.name, "diretorio": folder,
                                 "bytes": None if folder else info.st_size,
                                 "modo": oct(stat.S_IMODE(info.st_mode))})
    return sorted(rows, key=lambda x: (not x["diretorio"], x["nome"]))


def read(root, relative):
    names = parts(relative)
    if not names:
        raise ValueError("informe um arquivo")
    with opened(root, names, False) as fd:
        if os.fstat(fd).st_size > LIMIT:
            raise ValueError("limite de 1 MiB excedido")
        with os.fdopen(os.dup(fd), "rb") as stream:
            data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("arquivo cresceu durante a leitura")
        return data


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from site_specs import SiteSpec
    from provision_site_account import read_manifest, manifest_path, verify
    parser = argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("action", choices=("list", "download"))
    parser.add_argument("relative", nargs="?", default="")
    parser.add_argument("--search", default="")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise PermissionError("verificação do manifesto requer root")
    from site_specs import _SLUG
    if not _SLUG.fullmatch(args.slug):
        raise ValueError("site inválido")
    record = read_manifest(manifest_path(args.slug))
    site = SiteSpec(args.slug, record["domain"], local=record["domain"].endswith(".test"))
    verify(site, record)
    os.setgroups([])
    os.setgid(record["gid"])
    os.setuid(record["uid"])
    if args.action == "list":
        print(json.dumps(listing(site.root, args.relative, args.search), ensure_ascii=False))
    else:
        if sys.stdout.isatty():
            raise ValueError("redirecione o download para arquivo privado")
        sys.stdout.buffer.write(read(site.root, args.relative))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        raise SystemExit("FALHA: operação de arquivos recusada") from exc
