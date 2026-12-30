"""Bounded private Python app bundle, with no extraction or code execution.

The caller must stage bytes under the site UID and deploy transactionally.
No installation of third-party dependencies is authorized by a ZIP upload.
"""
from dataclasses import dataclass
import hashlib,io,re,stat,zipfile
from site_python_starter import probe_identity

MAX_ARCHIVE=4*1024*1024
MAX_TOTAL=8*1024*1024
MAX_FILE=2*1024*1024
MAX_ENTRIES=100
SEGMENT=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}\Z")
SUFFIXES={'.py','.html','.htm','.css','.js','.json','.txt','.md','.csv','.svg','.png','.jpg','.jpeg','.webp','.ico','.woff','.woff2'}
DENY={'__pycache__','venv','env','requirements.txt','pyproject.toml','setup.py','setup.cfg','pipfile','poetry.lock','package.json','node_modules'}


def path_parts(name):
    if not isinstance(name,str) or len(name)>240 or name.endswith('/'):
        raise ValueError('caminho de aplicacao invalido')
    parts=name.split('/')
    if len(parts)>8 or any(not SEGMENT.fullmatch(p) or p in ('.','..') or p.endswith('.') or p.lower() in DENY for p in parts):
        raise ValueError('caminho de aplicacao invalido')
    # Never allow the managed environment, bytecode, dependency metadata,
    # executable binaries, databases, or dotfiles in the deployment archive.
    if any(p.startswith('.') for p in parts):raise ValueError('caminho reservado')
    return parts


@dataclass(frozen=True)
class Bundle:
    files:tuple
    digest:str
    size:int


def read_bundle(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_ARCHIVE:
        raise ValueError('arquivo ZIP invalido')
    files={};names={};explicit=set();size=0
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries=archive.infolist()
            if not 1<=len(entries)<=MAX_ENTRIES:raise ValueError('quantidade de arquivos invalida')
            for item in entries:
                # orig_filename retains NULs that ZipInfo.filename truncates.
                if item.orig_filename!=item.filename:raise ValueError('nome ZIP invalido')
                name=item.filename;folder=item.is_dir();clean=name.removesuffix('/') if folder else name
                parts=path_parts(clean);key=clean.casefold()
                if key in explicit or (key in names and (not folder or names[key]!=(clean,True))):
                    raise ValueError('nome ZIP duplicado')
                explicit.add(key)
                for n in range(1,len(parts)):
                    parent='/'.join(parts[:n]);known=names.get(parent.casefold())
                    if known is not None and known!=(parent,True):raise ValueError('conflito de caminhos')
                    # Record implied folders, checked against later entries.
                    if known is None:names[parent.casefold()]=(parent,True)
                if not folder and any(old.startswith(key+'/') for old in names):raise ValueError('conflito de caminhos')
                mode=(item.external_attr>>16)&0xffff;kind=stat.S_IFMT(mode)
                if item.flag_bits&1 or kind not in ((0,stat.S_IFDIR) if folder else (0,stat.S_IFREG)) or mode&0o7000:
                    raise ValueError('tipo de arquivo ZIP nao permitido')
                names[key]=(clean,folder)
                if folder:
                    if item.file_size:raise ValueError('diretorio ZIP invalido')
                    with archive.open(item) as stream:
                        if stream.read(1):raise ValueError('diretorio ZIP invalido')
                    continue
                suffix='.'+parts[-1].rsplit('.',1)[-1].lower() if '.' in parts[-1] else ''
                if suffix not in SUFFIXES or item.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
                    raise ValueError('tipo de arquivo nao suportado')
                if item.file_size>MAX_FILE or size+item.file_size>MAX_TOTAL:
                    raise ValueError('aplicacao excede limite')
                with archive.open(item) as stream:
                    body=stream.read(MAX_FILE+1)
                if len(body)!=item.file_size or len(body)>MAX_FILE:raise ValueError('arquivo ZIP divergente')
                files[clean]=body;size+=len(body)
    except (zipfile.BadZipFile,NotImplementedError,RuntimeError,EOFError,OSError) as exc:
        raise ValueError('arquivo ZIP invalido') from exc
    if not files.get('application.py'):raise ValueError('application.py obrigatorio')
    # Reserve a canonical package init so importing app never resolves an
    # unrelated namespace package. Application modules use relative imports.
    if '__init__.py' in files or '__init__.py' in names:raise ValueError('arquivo reservado')
    files['__init__.py']=b''
    digest=hashlib.sha256()
    for name,body in sorted(files.items()):
        digest.update(name.encode('ascii')+b'\0'+len(body).to_bytes(8,'big')+body)
    return Bundle(tuple(sorted(files.items())),digest.hexdigest(),size)


def wrapper(protocol,fingerprint):
    """Fixed main:app delegates to an uploaded package, preserving probe route."""
    name,marker=probe_identity(fingerprint);path='/'+name
    preamble='from uploaded_app.application import app as user_app\n'
    if protocol=='wsgi':
        return (preamble+
            "def app(environ, start_response):\n"
            f"    if environ.get('PATH_INFO') != {path!r}: return user_app(environ, start_response)\n"
            f"    body = {marker.encode('ascii')!r}\n"
            "    start_response('200 OK', [('Content-Type', 'text/plain'), ('Content-Length', str(len(body)))])\n"
            "    return [body]\n").encode('ascii')
    if protocol=='asgi':
        return (preamble+
            "async def app(scope, receive, send):\n"
            f"    if scope.get('type') != 'http' or scope.get('path') != {path!r}: return await user_app(scope, receive, send)\n"
            "    await send({'type':'http.response.start','status':200,'headers':[(b'content-type',b'text/plain')]})\n"
            f"    await send({{'type':'http.response.body','body':{marker.encode('ascii')!r}}})\n").encode('ascii')
    raise ValueError('protocolo invalido')
