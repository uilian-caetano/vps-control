"""Bounded file operations under a verified site identity; never modify as root."""
import argparse
from contextlib import ExitStack, contextmanager
import json
import hashlib
import io
import shutil
import uuid
import zipfile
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


@contextmanager
def parent(root, relative):
    names = parts(relative)
    if not names:
        raise ValueError("operação na raiz proibida")
    with opened(root, names[:-1], True) as fd:
        yield fd, names[-1]


def rename_new(source_fd, source, target_fd, target):
    # Debian/Linux: atomic rename, refusing to replace any existing destination.
    import ctypes
    import errno
    libc = ctypes.CDLL(None, use_errno=True)
    fn = getattr(libc, "renameat2", None)
    if fn is None:
        raise OSError(errno.ENOSYS, "renameat2 indisponível")
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    if fn(source_fd, os.fsencode(source), target_fd, os.fsencode(target), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def mkdir(root, relative):
    with parent(root, relative) as (fd, name):
        os.mkdir(name, 0o755, dir_fd=fd)
        child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        try:
            if not validate(os.fstat(child), os.fstat(fd).st_dev, True):
                raise PermissionError("diretório divergente")
            os.fchmod(child, 0o755)
        finally:
            os.close(child)
        os.fsync(fd)


def write(root, relative, data, expected=None):
    if not isinstance(data, bytes) or len(data) > LIMIT:
        raise ValueError("limite de 1 MiB excedido")
    if expected is not None and not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("SHA-256 inválido")
    with parent(root, relative) as (fd, name):
        mode = 0o644
        before = None
        if expected is not None:
            with opened(root, parts(relative), False) as original:
                before = os.fstat(original)
                if before.st_size > LIMIT:
                    raise ValueError("arquivo grande")
                with os.fdopen(os.dup(original), "rb") as source:
                    content = source.read(LIMIT + 1)
                if len(content) > LIMIT or hashlib.sha256(content).hexdigest() != expected:
                    raise ValueError("arquivo alterado; leia novamente")
                mode = stat.S_IMODE(before.st_mode) & 0o755
        temp = ".vps-write-" + uuid.uuid4().hex
        created = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(created, "wb") as output:
                output.write(data)
                output.flush()
                os.fchmod(output.fileno(), mode)
                os.fsync(output.fileno())
            if before is None:
                rename_new(fd, temp, fd, name)
            else:
                current = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if ((current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns) !=
                        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)):
                    raise ValueError("arquivo alterado; leia novamente")
                if not validate(current, os.fstat(fd).st_dev, False):
                    raise PermissionError("arquivo divergente")
                os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass
    return hashlib.sha256(data).hexdigest()


def move(root, relative, destination):
    with parent(root, relative) as (src, name), parent(root, destination) as (dst, target):
        info = os.stat(name, dir_fd=src, follow_symlinks=False)
        if not validate(info, os.fstat(src).st_dev, stat.S_ISDIR(info.st_mode)):
            raise PermissionError("origem insegura")
        rename_new(src, name, dst, target)
        os.fsync(src)
        os.fsync(dst)


def remove(root, relative):
    with parent(root, relative) as (fd, name):
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        folder = stat.S_ISDIR(info.st_mode)
        if not validate(info, os.fstat(fd).st_dev, folder):
            raise PermissionError("objeto inseguro")
        if folder:
            os.rmdir(name, dir_fd=fd)  # Never recursively delete project data.
        else:
            os.unlink(name, dir_fd=fd)
        os.fsync(fd)


def chmod(root, relative, mode):
    names = parts(relative)
    if not names:
        raise ValueError("permissão da raiz não pode ser alterada")
    with parent(root, relative) as (fd, name):
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        folder = stat.S_ISDIR(info.st_mode)
        allowed = {0o700, 0o750, 0o755} if folder else {0o600, 0o640, 0o644}
        if mode not in allowed:
            raise ValueError("modo não permitido")
        with opened(root, names, folder) as target:
            os.fchmod(target, mode)


ZIP_LIMIT = 8 * 1024 * 1024
ZIP_EXPANDED = 16 * 1024 * 1024


def extract(root, relative, data):
    """Extract into a new folder only. Validate metadata before writing any entry."""
    if not isinstance(data, bytes) or len(data) > ZIP_LIMIT:
        raise ValueError("ZIP excede 8 MiB")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_ENTRIES:
            raise ValueError("muitas entradas")
        seen, files, total = set(), set(), 0
        for item in entries:
            names = parts(item.filename[:-1] if item.is_dir() else item.filename)
            if not names:
                raise ValueError("entrada vazia")
            name = "/".join(names)
            kind = stat.S_IFMT(item.external_attr >> 16)
            if name in seen or item.flag_bits & 1 or kind not in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG):
                raise ValueError("entrada ZIP insegura")
            if item.file_size > LIMIT or (item.file_size > 0 and item.file_size > 100 * max(1, item.compress_size)):
                raise ValueError("limite ou taxa de expansão excedida")
            total += item.file_size
            seen.add(name)
            if not item.is_dir():
                files.add(name)
        if total > ZIP_EXPANDED:
            raise ValueError("ZIP expandido excede 16 MiB")
        for name in seen:
            names = name.split("/")
            if any("/".join(names[:i]) in files for i in range(1, len(names))):
                raise ValueError("conflito de caminhos")
        with parent(root, relative) as (fd, target):
            temp = ".vps-extract-" + uuid.uuid4().hex
            os.mkdir(temp, 0o700, dir_fd=fd)
            base = Path("/proc/self/fd") / str(fd) / temp
            try:
                directories = set()
                for item in entries:
                    names = parts(item.filename[:-1] if item.is_dir() else item.filename)
                    for index in range(1, len(names) + (1 if item.is_dir() else 0)):
                        name = "/".join(names[:index])
                        if name not in directories:
                            mkdir(base, name)
                            directories.add(name)
                    if not item.is_dir():
                        with archive.open(item) as source:
                            content = source.read(LIMIT + 1)
                        if len(content) != item.file_size:
                            raise ValueError("tamanho ZIP divergente")
                        write(base, "/".join(names), content)
                staging = os.open(temp, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    os.fchmod(staging, 0o755)
                finally:
                    os.close(staging)
                rename_new(fd, temp, fd, target)
                os.fsync(fd)
            finally:
                if os.path.lexists(base):
                    shutil.rmtree(temp, dir_fd=fd)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from site_specs import SiteSpec
    from provision_site_account import read_manifest, manifest_path, verify, state_lock
    parser = argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("action", choices=("list", "download", "mkdir", "upload", "replace", "move", "remove", "chmod", "extract"))
    parser.add_argument("relative", nargs="?", default="")
    parser.add_argument("--search", default="")
    parser.add_argument("--destination")
    parser.add_argument("--sha256")
    parser.add_argument("--mode", choices=("600","640","644","700","750","755"))
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise PermissionError("verificação do manifesto requer root")
    from site_specs import _SLUG
    if not _SLUG.fullmatch(args.slug):
        raise ValueError("site inválido")
    if args.action not in ("list", "download") and not args.confirm:
        raise ValueError("confirmação obrigatória")
    lock = state_lock()
    record = read_manifest(manifest_path(args.slug))
    site = SiteSpec(args.slug, record["domain"], local=record["domain"].endswith(".test"))
    verify(site, record)
    os.setgroups([])
    os.setgid(record["gid"])
    os.setuid(record["uid"])
    if args.action == "list":
        print(json.dumps(listing(site.root, args.relative, args.search), ensure_ascii=False))
    elif args.action == "download":
        if sys.stdout.isatty():
            raise ValueError("redirecione o download para arquivo privado")
        sys.stdout.buffer.write(read(site.root, args.relative))
    elif args.action == "mkdir":
        mkdir(site.root, args.relative)
    elif args.action in ("upload", "replace"):
        if sys.stdin.isatty() or (args.action == "replace" and not args.sha256):
            raise ValueError("informe conteúdo por stdin e hash anterior para substituir")
        print(write(site.root, args.relative, sys.stdin.buffer.read(LIMIT + 1),
                    args.sha256 if args.action == "replace" else None))
    elif args.action == "move":
        move(site.root, args.relative, args.destination or "")
    elif args.action == "remove":
        remove(site.root, args.relative)
    elif args.action == "chmod":
        if args.mode is None:
            raise ValueError("modo obrigatório")
        chmod(site.root, args.relative, int(args.mode, 8))
    elif args.action == "extract":
        if sys.stdin.isatty():
            raise ValueError("informe ZIP por stdin")
        extract(site.root, args.relative, sys.stdin.buffer.read(ZIP_LIMIT + 1))
    os.close(lock)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        raise SystemExit("FALHA: operação de arquivos recusada") from exc
